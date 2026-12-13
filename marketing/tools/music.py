"""Writes assets/music.wav: an original, upbeat background track for the promo video.

Made from scratch with numpy (marimba-style arpeggio, warm pad, bass, soft kick and shaker), so there is
nothing to license. Run: python3 marketing/tools/music.py [seconds]
"""
import sys
import wave
from pathlib import Path

import numpy as np

SR = 44100
SECONDS = float(sys.argv[1]) if len(sys.argv) > 1 else 45.0
BPM = 104
BEAT = 60 / BPM
rng = np.random.default_rng(7)
n_total = int(SR * SECONDS)
mix = np.zeros((n_total, 2))


def hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def add(sig: np.ndarray, start: float, gain: float = 1.0, pan: float = 0.0) -> None:
    i = int(start * SR)
    if i >= n_total:
        return
    sig = sig[: n_total - i] * gain
    mix[i:i + len(sig), 0] += sig * (1 - pan) / 2 ** 0.5
    mix[i:i + len(sig), 1] += sig * (1 + pan) / 2 ** 0.5


def env(n: int, attack: float, decay: float) -> np.ndarray:
    t = np.arange(n) / SR
    return np.minimum(1, t / attack) * np.exp(-t / decay)


def marimba(midi: float, dur: float = 0.6) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = hz(midi)
    tone = np.sin(2 * np.pi * f * t) + 0.25 * np.sin(2 * np.pi * f * 4 * t) * np.exp(-t / 0.05)
    return tone * env(n, 0.003, 0.22)


def pad(midis: list[int], dur: float) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for m in midis:
        for det in (-0.08, 0.08):
            f = hz(m + det)
            out += np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * 2 * f * t) + 0.12 * np.sin(2 * np.pi * 3 * f * t)
    shape = np.minimum(1, t / 0.6) * np.minimum(1, (dur - t) / 0.6)
    return out * shape / (len(midis) * 2)


def bass(midi: float, dur: float) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = hz(midi)
    return (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * 2 * f * t)) * env(n, 0.01, 0.35)


def kick() -> np.ndarray:
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    f = 50 + 90 * np.exp(-t / 0.03)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.12)


def shaker(accent: bool) -> np.ndarray:
    n = int(0.08 * SR)
    noise = rng.standard_normal(n)
    hp = np.diff(noise, prepend=0)  # crude high-pass
    return hp * env(n, 0.004, 0.025) * (1.0 if accent else 0.55)


# Major-key loop in G: G - D - Em - C (one bar each), voiced around the middle of the keyboard.
CHORDS = [(55, [55, 59, 62, 67]), (50, [57, 62, 66, 69]), (52, [55, 59, 64, 67]), (48, [55, 60, 64, 67])]
ARP = [0, 2, 1, 3, 2, 1, 3, 2]  # an eighth-note pattern over the chord tones
bar = 4 * BEAT
n_bars = int(np.ceil(SECONDS / bar))
for b in range(n_bars):
    root, tones = CHORDS[b % 4]
    t0 = b * bar
    add(pad(tones, bar + 0.6), t0, 0.16)
    intro = b == 0
    for k, idx in enumerate(ARP):
        note = tones[idx] + 12
        add(marimba(note), t0 + k * BEAT / 2, 0.0 if intro and k < 4 else 0.20, pan=-0.35 if k % 2 else 0.35)
    for beat in range(4):
        tb = t0 + beat * BEAT
        if not intro:
            if beat in (0, 2):
                add(kick(), tb, 0.55)
            add(bass(root - 12 + (7 if beat == 3 else 0), BEAT * 0.9), tb, 0.30)
        for s in range(4):
            add(shaker(s == 2), tb + s * BEAT / 4, 0.0 if intro else 0.10, pan=0.25)

# Gentle fades, then normalise.
t = np.arange(n_total) / SR
fade = np.minimum(1, t / 0.8) * np.minimum(1, (SECONDS - t) / 2.5)
mix *= fade[:, None]
mix /= np.max(np.abs(mix)) / 0.8
out = Path(__file__).resolve().parent.parent / "assets" / "music.wav"
with wave.open(str(out), "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes((mix * 32767).astype("<i2").tobytes())
print(out, f"{SECONDS:.1f}s")
