"""Sound for the reels (since 29.11.2026): self-made, licence-free audio, synthesised with numpy.

render(spec, tl, out_wav) writes a 44.1 kHz stereo WAV that matches the reel timeline
(reel.timeline): a soft beat for the whole reel plus effects on the key moments
  T_ASK   "Fair or fault?"   two rising plucks
  T_READ  question moves up  whoosh
  T_MID   middle part        ticks (countdown / rows) or a rising sweep (guess_number)
  T_CALL  verdict            FAIR = bright chime, FAULT = low double buzz
Starts and ends quietly, so the loop has no click. Nothing is downloaded, no music rights.
"""
import wave

import numpy as np

SR = 44100
BPM = 112
NOTE = {"C3": 130.81, "E3": 164.81, "A3": 220.0, "C4": 261.63, "E4": 329.63, "G4": 392.0, "A4": 440.0,
        "C5": 523.25, "E5": 659.25, "G5": 783.99, "A5": 880.0, "C6": 1046.5, "E6": 1318.5, "G6": 1568.0}


def _env(n, a=0.005, d=0.3):
    t = np.arange(n) / SR
    return np.minimum(1, t / a) * np.exp(-t / d)


def pluck(f, dur=0.45, d=0.18):
    n = int(SR * dur); t = np.arange(n) / SR
    tone = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) + 0.12 * np.sin(6 * np.pi * f * t)
    return tone * _env(n, 0.004, d)


def kick(dur=0.32):
    n = int(SR * dur); t = np.arange(n) / SR
    f = 45 + 85 * np.exp(-t / 0.04)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.002, 0.12)


def noise(dur, d, seed, hp=True):
    n = int(SR * dur)
    x = np.random.default_rng(seed).standard_normal(n)
    if hp:
        x = np.diff(x, prepend=0)  # crude high-pass -> hi-hat
    return x * _env(n, 0.002, d)


def whoosh(dur=0.45):
    n = int(SR * dur); t = np.arange(n) / SR
    x = np.random.default_rng(7).standard_normal(n)
    x = np.convolve(x, np.ones(18) / 18, mode="same")  # soft low-pass
    return x * np.sin(np.pi * t / dur) ** 2


def buzz(f, dur=0.32):
    n = int(SR * dur); t = np.arange(n) / SR
    x = np.tanh(3 * np.sin(2 * np.pi * f * t)) + 0.5 * np.sin(2 * np.pi * f * 0.5 * t)
    return x * _env(n, 0.006, 0.22)


def sweep(f0, f1, dur):
    n = int(SR * dur); t = np.arange(n) / SR
    f = f0 * (f1 / f0) ** (t / dur)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.minimum(1, t / 0.05) * np.minimum(1, (dur - t) / 0.08) * 0.5


def add(buf, x, at, gain):
    i = int(at * SR)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(x))
    buf[i:j] += gain * x[: j - i]


def ticks(spec, tl):
    fmt, m = spec["format"], tl["T_MID"]
    if fmt == "refs_view":
        return [m, m + 0.8, m + 1.6], m + 1.8
    if fmt == "three_second_call":
        return [m, m + 1.0, m + 2.0], None
    if fmt in ("checklist", "compare"):
        import reel  # CHECK_STEP lives there
        return [m + 0.2 + i * reel.CHECK_STEP + 0.6 for i in range(len(spec["rows"]))], None
    if fmt == "spec_sheet":
        return [m + i * 0.6 for i in range(len(spec["rows"]))], None
    return [], None


def render(spec, tl, out_wav):
    total = tl["T_END"]
    n = int(SR * total) + 1
    beat = np.zeros(n); fx = np.zeros(n)
    # beat: kick on 1 and 3, hat on the off-beats, pluck melody on each bar
    spb = 60 / BPM
    melody = ["A3", "C4", "E4", "G4", "E4", "C4"]
    k = 0
    while k * spb < total:
        t = k * spb
        if k % 2 == 0:
            add(beat, kick(), t, 0.55)
        add(beat, noise(0.08, 0.025, k), t + spb / 2, 0.06)
        if k % 4 == 0:
            add(beat, pluck(NOTE[melody[(k // 4) % len(melody)]], 0.9, 0.35), t, 0.16)
        k += 1
    # effects
    add(fx, pluck(NOTE["E5"]), tl["T_ASK"], 0.35)
    add(fx, pluck(NOTE["A5"]), tl["T_ASK"] + 0.12, 0.35)
    add(fx, whoosh(), tl["T_READ"] - 0.05, 0.25)
    tk, hit = ticks(spec, tl)
    for t in tk:
        add(fx, pluck(NOTE["A5"] * 2, 0.12, 0.03), t, 0.3)
        add(fx, noise(0.05, 0.012, int(t * 100)), t, 0.12)
    if hit:
        add(fx, pluck(NOTE["C5"], 0.3, 0.08), hit, 0.3)
    if spec["format"] == "guess_number":
        add(fx, sweep(300, 900, 2.4), tl["T_MID"], 0.18)
    if spec["verdict"].upper() == "FAIR":
        for i, nm in enumerate(["C6", "E6", "G6"]):
            add(fx, pluck(NOTE[nm], 0.9, 0.35), tl["T_CALL"] + i * 0.07, 0.3)
    else:
        add(fx, buzz(NOTE["E3"]), tl["T_CALL"], 0.3)
        add(fx, buzz(NOTE["C3"]), tl["T_CALL"] + 0.2, 0.3)
    # beat ducks a little under the verdict, fades at the very end (loop without click)
    t = np.arange(n) / SR
    duck = 1 - 0.35 * np.clip((t - tl["T_CALL"]) / 0.2, 0, 1) * np.clip((tl["T_CALL"] + 1.4 - t) / 0.3, 0, 1)
    mix = beat * duck + fx
    mix *= np.clip(t / 0.03, 0, 1) * np.clip((total - t) / 0.35, 0, 1)
    mix = mix / (np.abs(mix).max() + 1e-9)
    mix = np.tanh(2.2 * mix) / np.tanh(2.2) * 0.89  # soft limiter: louder on phones, peak about -1 dBFS
    # light stereo width: effects slightly wider than the beat
    left = mix + 0.08 * np.roll(fx, 220); right = mix - 0.08 * np.roll(fx, 220)
    st = np.clip(np.stack([left, right], 1), -1, 1)
    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((st * 32767).astype("<i2").tobytes())
