"""Procedural music bed: original, royalty-free, generated from a seed.

A slow minor pad with a soft pulse, so a job needs no licensed audio and the
same seed always renders the same bed.
"""
from __future__ import annotations

import array
import hashlib
import math
import random
import wave

SR = 44100

# semitone offsets from the root for a minor progression: i - VI - III - VII
PROGRESSIONS = [
    [0, 3, 7, 12],
    [-4, 0, 3, 8],
    [-9, -4, 0, 3],
    [-2, 3, 7, 12],
]


def _freq(semi: int, root: int = 55) -> float:
    return root * (2 ** (semi / 12.0))


def generate(path: str, duration: float, seed_text: str = "zvs", energy: float = 0.5) -> dict:
    rnd = random.Random(int(hashlib.sha256(seed_text.encode()).hexdigest()[:8], 16))
    total = int(duration * SR)
    bar = 4.0  # seconds per chord
    left = array.array("h", bytes(total * 2))
    right = array.array("h", bytes(total * 2))

    chords = rnd.choice(PROGRESSIONS)
    root = rnd.choice([49, 55, 58, 62])

    # pad
    for i in range(total):
        t = i / SR
        ci = int(t / bar) % len(chords)
        chord = chords[ci:] + chords[:ci]
        # local envelope inside the chord, slow swell
        local = (t % bar) / bar
        env = 0.55 + 0.45 * math.sin(math.pi * local)
        s = 0.0
        for k, semi in enumerate(chord):
            f = _freq(semi, root)
            detune = 1.0 + (k - 1.5) * 0.0015
            s += math.sin(2 * math.pi * f * t * detune) * (0.9 / (k + 1.6))
            s += 0.25 * math.sin(2 * math.pi * f * 2 * t) * (0.5 / (k + 1.6))
        s *= env * 0.22 * (0.6 + 0.4 * energy)
        pan = 0.5 + 0.25 * math.sin(2 * math.pi * 0.07 * t)
        left[i] = int(max(-1, min(1, s * (1 - pan))) * 32000)
        right[i] = int(max(-1, min(1, s * pan)) * 32000)

    # soft pulse every beat
    beat = 60.0 / rnd.choice([84, 90, 96])
    n_beats = int(duration / beat)
    for b in range(n_beats):
        start = int(b * beat * SR)
        length = int(0.14 * SR)
        for i in range(length):
            idx = start + i
            if idx >= total:
                break
            t = i / SR
            env = math.exp(-t * 28)
            s = math.sin(2 * math.pi * 58 * t) * env * 0.5 * (0.5 + energy)
            left[idx] = max(-32000, min(32000, left[idx] + int(s * 32000)))
            right[idx] = max(-32000, min(32000, right[idx] + int(s * 32000)))

    # air: filtered noise swell every other bar
    for b in range(0, int(duration / (bar * 2)) + 1):
        start = int(b * bar * 2 * SR)
        length = int(1.6 * SR)
        lp = 0.0
        for i in range(length):
            idx = start + i
            if idx >= total:
                break
            t = i / SR
            env = math.sin(math.pi * min(1.0, t / 1.6)) ** 2
            lp = lp * 0.92 + rnd.uniform(-1, 1) * 0.08
            s = lp * env * 0.05
            left[idx] = max(-32000, min(32000, left[idx] + int(s * 32000)))
            right[idx] = max(-32000, min(32000, right[idx] + int(s * 32000)))

    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        frames = array.array("h", bytes(total * 4))
        frames[0::2] = left
        frames[1::2] = right
        w.writeframes(frames.tobytes())
    return {"path": path, "duration": duration, "chords": chords, "root": root}
