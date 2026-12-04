// Raid Call: reads attack steps aloud with the browser's own speech synthesis. Nothing leaves the machine.

export const raidCallSupported = () => typeof window !== "undefined" && "speechSynthesis" in window;

/** Coordinates are for the eyes, not the ears: "Deploy 4 Giant at (480, 900)." becomes "Deploy 4 Giant." */
export const spoken = (text: string) =>
  text
    .replace(/\s*\(\s*-?\d[^)]*\)/g, "")
    .replace(/\s{2,}/g, " ")
    .trim();

export function say(text: string) {
  if (!raidCallSupported()) return;
  const u = new SpeechSynthesisUtterance(spoken(text));
  u.rate = 1.05;
  window.speechSynthesis.speak(u);
}

export function stopSpeaking() {
  if (raidCallSupported()) window.speechSynthesis.cancel();
}
