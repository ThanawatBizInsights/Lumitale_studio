"""Synthesize a 120 BPM test song with known structure, for pipeline tests.

Structure (4/4, 2.0 s per bar): intro 4 bars | verse 8 | chorus 8 | verse 8 | chorus 8 | outro 4
= 40 bars = 80 s. "Vocals" are vibrato tones on known phrases; an LRC with
matching timestamps is written alongside.

Usage: python scripts/make_test_song.py OUT_DIR
"""
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 44100
BPM = 120
BEAT = 60 / BPM
BAR = 4 * BEAT
SECTIONS = [("intro", 4, 0.25), ("verse", 8, 0.5), ("chorus", 8, 1.0), ("verse", 8, 0.5),
            ("chorus", 8, 1.0), ("outro", 4, 0.25)]
LYRICS = {"verse": ["walking through the amber light", "every shadow says your name",
                    "holding on to fading stars", "I will find my way again"],
          "chorus": ["shine on shine on", "lumi carry me home", "shine on shine on", "never walk alone"]}


def tone(f, dur, amp=0.2, vib=0.0):
    t = np.arange(int(dur * SR)) / SR
    ph = 2 * np.pi * f * t + (vib * np.sin(2 * np.pi * 5.5 * t))
    env = np.minimum(1, t / 0.02) * np.minimum(1, (dur - t) / 0.05)
    return amp * np.sin(ph) * env


def kick():
    t = np.arange(int(0.25 * SR)) / SR
    return 0.9 * np.sin(2 * np.pi * (50 + 100 * np.exp(-t * 30)) * t) * np.exp(-t * 12)


def snare():
    t = np.arange(int(0.18 * SR)) / SR
    return 0.4 * np.random.default_rng(0).standard_normal(len(t)) * np.exp(-t * 25)


def main(out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    total = sum(b for _, b, _ in SECTIONS) * BAR
    mix = np.zeros(int(total * SR) + SR)
    lrc, t0 = [], 0.0
    roots = [220.0, 174.6, 196.0, 164.8]
    for name, bars, energy in SECTIONS:
        for bar in range(bars):
            bstart = t0 + bar * BAR
            for beat in range(4):
                bt = bstart + beat * BEAT
                i = int(bt * SR)
                k = kick() * (0.4 + 0.6 * energy)
                mix[i:i + len(k)] += k
                if beat in (1, 3) and energy >= 0.5:
                    s = snare() * energy
                    mix[i:i + len(s)] += s
                if energy >= 1.0:
                    hh = snare()[: int(0.04 * SR)] * 0.15
                    j = int((bt + BEAT / 2) * SR)
                    mix[j:j + len(hh)] += hh
            pad = tone(roots[bar % 4] / 2, BAR, 0.08 + 0.1 * energy)
            i = int(bstart * SR)
            mix[i:i + len(pad)] += pad
        if name in LYRICS:
            for li, line in enumerate(LYRICS[name]):
                start = t0 + li * 2 * BAR + BEAT * 0.5
                dur = 2 * BAR - BEAT * 1.5
                v = tone(roots[li % 4] * 2, dur, 0.18 + 0.1 * energy, vib=2.0)
                i = int(start * SR)
                mix[i:i + len(v)] += v
                m, s = divmod(start, 60)
                lrc.append(f"[{int(m):02d}:{s:05.2f}] {line}")
        t0 += bars * BAR
    mix = mix[: int(total * SR)]
    mix = 0.89 * mix / np.max(np.abs(mix))
    stereo = np.stack([mix, mix], axis=1)
    sf.write(out_dir / "test_song.wav", stereo, SR, subtype="PCM_24")
    (out_dir / "test_song.lrc").write_text("\n".join(lrc) + "\n", encoding="utf-8")
    plain = []
    for name, _, _ in SECTIONS:
        if name in LYRICS:
            plain.append(f"[{name.capitalize()}]")
            plain += LYRICS[name]
            plain.append("")
    (out_dir / "test_song.txt").write_text("\n".join(plain), encoding="utf-8")
    print(f"wrote {out_dir}/test_song.wav ({total:.1f}s), .lrc, .txt")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "."))
