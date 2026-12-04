import asyncio
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app import db, game_data, llm, war_targets
from app.main import app
from app.routes import clan as clan_route
from app.war_targets import MatchFlag, MatchFlags, assign, build_targets, fetch_profiles, score_pair

client = TestClient(app)


def maxed(th):
    """A profile whose heroes are all at the maximum level for Town Hall `th` (read from game data, not typed)."""
    return {
        "heroes": [
            {"name": n, "level": game_data.max_hero_level(n, th)}
            for n in game_data.home_hero_names()
            if game_data.max_hero_level(n, th)
        ]
    }


def member(tag, th, pos):
    return {"tag": tag, "name": tag.strip("#"), "town_hall": th, "map_position": pos}


def test_max_hero_level_comes_from_game_data():
    assert game_data.max_hero_level("Barbarian King", 7) >= 1
    assert game_data.max_hero_level("Archer Queen", 7) is None  # not unlocked before her Town Hall
    assert (
        game_data.max_hero_level("Grand Warden", 10) is None
        and game_data.max_hero_level("Grand Warden", 11) >= 1
    )
    assert game_data.max_hero_level("Nobody", 14) is None


def test_town_hall_points():
    enemy = member("#E", 14, 1)
    full = maxed(14)
    assert (
        score_pair(member("#M", 14, 1), full, enemy)["score"] == 100
    )  # equal Town Hall, heroes at the maximum
    assert score_pair(member("#M", 13, 1), full, enemy)["th_points"] == 25  # one level below: -25
    assert score_pair(member("#M", 15, 1), full, enemy)["th_points"] == 40  # one level above: -10
    assert score_pair(member("#M", 11, 1), full, enemy)["th_points"] == 0  # never below 0


def test_hero_points_follow_levels_against_the_enemy_town_hall():
    enemy = member("#E", 14, 1)
    half = {"heroes": [{"name": h["name"], "level": h["level"] // 2} for h in maxed(14)["heroes"]]}
    s = score_pair(member("#M", 14, 1), half, enemy)
    assert 20 < s["hero_points"] < 26  # about half of 50
    none = score_pair(member("#M", 14, 1), {"heroes": []}, enemy)
    assert none["hero_points"] == 0 and all(
        d["level"] == 0 for d in none["hero_detail"]
    )  # heroes not owned count as level 0
    assert (
        score_pair(member("#M", 14, 1), None, enemy)["score"] is None
    )  # no profile: Unknown, not guessed


def test_assignment_matches_town_halls_not_just_positions():
    members = [member("#A", 14, 1), member("#B", 12, 2)]
    enemies = [
        member("#E1", 12, 1),
        member("#E2", 14, 2),
    ]  # the mirror (1 vs 1) would put the TH14 on the TH12
    profiles = {"#A": maxed(14), "#B": maxed(14)}
    out, left = assign(members, enemies, profiles)
    assert {(a["member"]["tag"], a["enemy"]["tag"]) for a in out} == {
        ("#A", "#E2"),
        ("#B", "#E1"),
    } and left == []
    assert [a["enemy"]["map_position"] for a in out] == [1, 2]  # listed in the enemy's map order


def test_weak_match_is_flagged_by_code_and_unknown_profile_is_not_assigned():
    members = [member("#A", 10, 1), member("#B", 14, 2)]
    enemies = [member("#E1", 14, 1), member("#E2", 14, 2)]
    out, left = assign(members, enemies, {"#A": maxed(10), "#B": None})
    assert [a["member"]["tag"] for a in out] == ["#A"] and out[0][
        "weak"
    ] is True  # 4 Town Halls below the enemy
    assert left[0]["member"]["tag"] == "#B" and "Unknown" in left[0]["reason"]


def critic(flags):
    def fake(*, model, prompt, schema, image=None):
        assert schema is MatchFlags
        return MatchFlags(flags=flags), False

    return fake


WAR = {
    "state": "inWar",
    "is_cwl": False,
    "team_size": 2,
    "members": [member("#A", 14, 1), member("#B", 10, 2)],
    "enemies": [member("#E1", 14, 1), member("#E2", 14, 2)],
}
PROFILES = {"#A": maxed(14), "#B": maxed(10)}


def test_critic_flags_are_attached_and_unknown_members_dropped(monkeypatch):
    monkeypatch.setattr(
        llm,
        "generate",
        critic(
            [
                MatchFlag(member_tag="#B", reason="Four Town Halls below."),
                MatchFlag(member_tag="#ZZZ", reason="not in the war"),
            ]
        ),
    )
    out = build_targets(WAR, PROFILES, {"cached": 0, "fetched": 2, "unknown": 0})
    flags = {a["member"]["tag"]: a["critic_flag"] for a in out["assignments"]}
    assert (
        flags == {"#A": None, "#B": "Four Town Halls below."}
        and out["critic"]["status"] == "ok"
        and len(out["critic"]["flags"]) == 1
    )
    assert out["rules"]["weak"] and out["war"] == {
        "state": "inWar",
        "is_cwl": False,
        "team_size": 2,
    }


def test_assignments_survive_a_critic_failure(monkeypatch):
    def broken(**kwargs):
        raise llm.LLMError("Model call budget reached.")

    monkeypatch.setattr(llm, "generate", broken)
    out = build_targets(WAR, PROFILES, {})
    assert len(out["assignments"]) == 2 and out["critic"] == {
        "status": "unavailable",
        "reason": "Model call budget reached.",
        "flags": [],
    }


class FakeClient:
    def __init__(self, failing=()):
        self.calls, self.running, self.peak, self.failing = 0, 0, 0, set(failing)

    async def get_player(self, tag):
        self.calls += 1
        self.running += 1
        self.peak = max(self.peak, self.running)
        await asyncio.sleep(0.01)
        self.running -= 1
        if tag in self.failing:
            raise RuntimeError("boom")
        return SimpleNamespace(
            tag=tag,
            name=tag,
            town_hall=14,
            heroes=[
                SimpleNamespace(name="Barbarian King", level=50, is_home_base=True),
                SimpleNamespace(name="Builder Hero", level=9, is_home_base=False),
            ],
        )


def test_profiles_are_cached_and_requests_are_limited(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    tags = [f"#T{i}" for i in range(12)]
    fake = FakeClient(failing={"#T3"})
    profiles, stats = asyncio.run(fetch_profiles(fake, tags))
    assert fake.peak <= war_targets.CONCURRENCY and fake.calls == 12
    assert profiles["#T3"] is None and stats == {"cached": 0, "fetched": 11, "unknown": 1}
    assert profiles["#T0"]["heroes"] == [
        {"name": "Barbarian King", "level": 50}
    ]  # builder base hero left out
    again, stats2 = asyncio.run(fetch_profiles(fake, tags))
    assert stats2["cached"] == 11 and fake.calls == 13  # only the failed one is asked again
    assert again["#T3"] is None


def test_cache_expires(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.save_profile("#X", {"tag": "#X"})
    assert (
        db.get_profile("#X", 600) == {"tag": "#X"}
        and db.get_profile("#X", -1) is None
        and db.get_profile("#none", 600) is None
    )


def war_object(state="inWar"):
    def side(ms):
        return SimpleNamespace(
            members=[
                SimpleNamespace(tag=t, name=t, town_hall=th, map_position=p) for t, th, p in ms
            ]
        )

    return SimpleNamespace(
        state=state,
        is_cwl=False,
        team_size=2,
        clan=side([("#A", 14, 1), ("#B", 10, 2)]),
        opponent=side([("#E1", 14, 1), ("#E2", 14, 2)]),
    )


def test_route(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(llm, "generate", critic([]))

    def login(war):
        async def _login():
            fake = FakeClient()

            async def current(tag):
                return war

            async def close():
                pass

            fake.get_current_war, fake.close = current, close
            return fake

        return _login

    monkeypatch.setattr(clan_route, "_login", login(war_object()))
    r = client.get("/clan/%232PP/war/targets")
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["assignments"]) == 2 and body["profiles"]["fetched"] == 2
    assert body["assignments"][0]["enemy"]["map_position"] == 1 and body["assignments"][0]["reason"]

    monkeypatch.setattr(clan_route, "_login", login(None))
    assert client.get("/clan/%232PP/war/targets").status_code == 409
    monkeypatch.setattr(clan_route, "_login", login(war_object("warEnded")))
    assert (
        client.get("/clan/%232PP/war/targets").json()["detail"]
        == "The clan is not in a war right now."
    )
    assert client.get("/clan/!!!/war/targets").status_code == 400
