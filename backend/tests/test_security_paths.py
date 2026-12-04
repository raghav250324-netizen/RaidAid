"""Item 4: a file path built from a request value can never leave its folder."""

import asyncio
import os

import pytest

from app import db, village
from app.security import UnsafePathError, safe_join


def test_a_plain_name_stays_inside(tmp_path):
    assert safe_join(tmp_path, "ABC.json") == tmp_path.resolve() / "ABC.json"


@pytest.mark.parametrize("name", ["../x.json", "..\\x.json", "a/../../x", "", ".", "bad\x00name"])
def test_traversal_and_odd_names_are_refused(tmp_path, name):
    with pytest.raises(UnsafePathError):
        safe_join(tmp_path, name)


def test_absolute_paths_are_refused(tmp_path):
    outside = tmp_path.parent / "elsewhere.json"
    with pytest.raises(UnsafePathError):
        safe_join(tmp_path, str(outside))


def test_a_sibling_folder_with_the_same_prefix_is_refused(tmp_path):
    base = tmp_path / "base"
    (tmp_path / "base-evil").mkdir()
    base.mkdir()
    with pytest.raises(UnsafePathError):
        safe_join(base, "../base-evil/x.json")


def test_a_symlink_out_of_the_folder_is_refused(tmp_path):
    base = tmp_path / "base"
    base.mkdir()
    (tmp_path / "secret").mkdir()
    link = base / "link"
    try:
        os.symlink(tmp_path / "secret", link, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("this account may not create symlinks")
    with pytest.raises(UnsafePathError):
        safe_join(base, "link/x.json")


def test_replay_read_with_a_crafted_tag_is_refused_and_reads_nothing_outside(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    folder = tmp_path / "players"
    folder.mkdir()
    (tmp_path / "secret.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(village, "REPLAY_PLAYERS", folder)
    monkeypatch.setattr(village.settings, "replay", True)
    with pytest.raises(village.VillageError):
        asyncio.run(village.fetch_village_state("#..\\..\\secret"))
    with pytest.raises(village.VillageError):
        village._replay_path(folder, "../secret")


def test_prompt_names_cannot_escape_the_prompt_folder():
    from app.agents.strategist import load_prompt

    with pytest.raises(UnsafePathError):
        load_prompt("../../config")
