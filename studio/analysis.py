"""Song analysis: tempo, beats, downbeats/bars, energy, sections, vocal phrases.

Everything here is local and free (librosa + numpy). The output,
``storyboard/analysis.json``, is the timing backbone for the storyboard and
for snapping every cut in Remotion.

Accuracy notes (surface these at Gate 1):
* Tempo/beats are reliable for steady pop/rock/EDM; check rubato ballads by ear.
* Downbeats are inferred from beat-level onset strength (phase with the
  strongest accent every ``beats_per_bar``). Override with
  ``--downbeat-offset`` if bar 1 is wrong.
* Sections come from structural segmentation and are labelled by energy and
  repetition. The names (verse/chorus) are guesses - rename them at Gate 1.
* Vocal phrases come from a mid-band energy detector on the harmonic part of
  the mix. With an isolated vocal stem (``--vocal-stem``) they're much better.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

HOP = 512


def _load(path: Path, sr: int = 22050):
    import librosa

    y, sr = librosa.load(str(path), sr=sr, mono=True)
    return y, sr


def _norm(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    lo, hi = np.percentile(x, 5), np.percentile(x, 95)
    return np.clip((x - lo) / (hi - lo + 1e-9), 0, 1)


def beats_and_tempo(y, sr, *, start_bpm: float | None = None):
    import librosa

    onset_env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP)
    kw = {"start_bpm": start_bpm} if start_bpm else {}
    tempo, beat_frames = librosa.beat.beat_track(onset_envelope=onset_env, sr=sr, hop_length=HOP,
                                                 trim=False, **kw)
    tempo = float(np.atleast_1d(tempo)[0])
    beat_times = librosa.frames_to_time(beat_frames, sr=sr, hop_length=HOP)
    return tempo, beat_frames, beat_times, onset_env


def refine_grid(onset_env: np.ndarray, sr: int, period: float, duration: float, span: float = 0.04):
    """Comb search: the (period, phase) whose grid best lines up with onset peaks.

    Beat trackers often lock a few percent off on synthetic or heavily
    quantised music and drift across the song; scoring the whole onset
    envelope against candidate grids fixes that to well under 0.1 BPM.
    """
    fps = sr / HOP
    env = np.maximum.reduce([onset_env, np.roll(onset_env, 1), np.roll(onset_env, -1)])  # +-1 frame tolerance
    best = (-1.0, period, 0.0)
    for p in np.linspace(period * (1 - span), period * (1 + span), 161):
        n_beats = int(duration / p)
        for ph in np.arange(0, p, 1 / fps):
            idx = np.round((ph + p * np.arange(n_beats)) * fps).astype(int)
            idx = idx[idx < len(env)]
            score = env[idx].mean()
            if score > best[0]:
                best = (score, p, ph)
    _, p, ph = best
    return np.arange(ph, duration - 1e-3, p), 60.0 / p


def fit_grid(beat_times: np.ndarray, duration: float, max_cv: float = 0.06):
    """Fit a constant-tempo grid when the song is steady (most pop/EDM/rock).

    Beat trackers drop or double beats in quiet passages; a DAW-style grid
    fitted by least squares over all detected beats is more useful for an
    editor. Returns (grid_times, bpm) or None if the tempo genuinely drifts.
    """
    ioi = np.diff(beat_times)
    if len(ioi) < 8:
        return None
    period = float(np.median(ioi))
    good = np.abs(ioi - period) < 0.25 * period
    if good.mean() < 0.6 or ioi[good].std() / period > max_cv:
        return None
    # integer beat index for every detected beat (robust to dropouts), then LSQ fit t = t0 + k*period
    k = np.round((beat_times - beat_times[0]) / period)
    A = np.vstack([np.ones_like(k), k]).T
    (t0, period), *_ = np.linalg.lstsq(A, beat_times, rcond=None)
    first = t0 - np.floor(t0 / period) * period
    grid = np.arange(first, duration - 1e-3, period)
    return grid, 60.0 / period


def downbeats(y, sr, beat_frames, onset_env, beats_per_bar: int = 4, offset: int | None = None) -> int:
    """Return the beat index (0..beats_per_bar-1) of the first downbeat.

    Scores each phase by harmonic change (chords tend to change on the
    downbeat) plus low-frequency onset strength (kick on "1"). Override with
    ``--downbeat-offset`` when the ear disagrees.
    """
    import librosa

    if offset is not None:
        return offset % beats_per_bar
    bf = np.clip(beat_frames, 0, len(onset_env) - 1)
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=HOP)
    cs = librosa.util.sync(chroma, bf, aggregate=np.median)[:, 1:]  # column i = beat i .. beat i+1
    cs = cs / (np.linalg.norm(cs, axis=0, keepdims=True) + 1e-9)
    change = np.r_[0.0, 1 - np.sum(cs[:, 1:] * cs[:, :-1], axis=0)]
    S = np.abs(librosa.stft(y, hop_length=HOP))
    low = librosa.onset.onset_strength(S=librosa.amplitude_to_db(S[:40]), sr=sr, hop_length=HOP)
    low_b = low[np.clip(bf, 0, len(low) - 1)]
    n = min(len(change), len(low_b))
    score = 2 * _norm(change[:n]) + _norm(low_b[:n])
    scores = [score[p::beats_per_bar].mean() if len(score[p::beats_per_bar]) else 0 for p in range(beats_per_bar)]
    return int(np.argmax(scores))


def sections(y, sr, beat_frames, bar_times, *, n_sections: int | None = None, min_bars: int = 4):
    """Structural segmentation: checkerboard novelty over bar-synchronous
    chroma, MFCC, loudness and onset density. Boundaries land on bar lines."""
    import librosa

    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=HOP)
    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13, hop_length=HOP)
    rms_f = librosa.feature.rms(y=y, hop_length=HOP)
    onset_f = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP)[None, : rms_f.shape[1]]
    n = min(chroma.shape[1], mfcc.shape[1], rms_f.shape[1], onset_f.shape[1])

    def z(x):
        return (x - x.mean(axis=1, keepdims=True)) / (x.std(axis=1, keepdims=True) + 1e-9)

    # energy/density rows are weighted up: arrangement changes drive MV section changes
    feats = np.vstack([z(chroma[:, :n]), z(mfcc[:, :n]), 4 * z(np.log1p(rms_f[:, :n] * 100)),
                       3 * z(onset_f[:, :n])])
    sync = librosa.util.sync(feats, beat_frames, aggregate=np.median)
    duration = librosa.get_duration(y=y, sr=sr)
    beat_times = librosa.frames_to_time(beat_frames, sr=sr, hop_length=HOP)

    # bar-synchronous features -> self-similarity -> Foote checkerboard novelty
    bar_frames = list(librosa.time_to_frames(bar_times, sr=sr, hop_length=HOP)) + [feats.shape[1]]
    B = np.stack([feats[:, a:max(a + 1, b)].mean(axis=1) for a, b in zip(bar_frames, bar_frames[1:])], axis=1)
    B = B / (np.linalg.norm(B, axis=0, keepdims=True) + 1e-9)
    nb = B.shape[1]
    ssm = B.T @ B
    L = min_bars
    sign = np.r_[-np.ones(L), np.ones(L)]
    kernel = np.outer(sign, sign) * np.outer(np.hanning(2 * L + 2)[1:-1], np.hanning(2 * L + 2)[1:-1])
    pad = np.pad(ssm, L, mode="edge")
    novelty = np.array([np.sum(pad[j:j + 2 * L, j:j + 2 * L] * kernel) for j in range(nb)])
    novelty = np.maximum(novelty, 0)

    # peak picking: local maxima at least min_bars apart; strongest first
    order = np.argsort(novelty)[::-1]
    target = n_sections - 1 if n_sections else None
    thresh = novelty.mean() + 0.5 * novelty.std()
    picked: list[int] = []
    for j in order:
        if j < min_bars or j > nb - min_bars // 2:
            continue
        if target is None and novelty[j] < thresh:
            break
        if all(abs(j - k) >= min_bars for k in picked):
            picked.append(int(j))
        if target is not None and len(picked) >= target:
            break
    edges = [0.0] + sorted(float(bar_times[j]) for j in picked if j < len(bar_times)) + [duration]

    # per-section descriptors for labelling
    rms = librosa.feature.rms(y=y, hop_length=HOP)[0]
    rms_t = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=HOP)
    out = []
    for i, (a, b) in enumerate(zip(edges, edges[1:])):
        m = (rms_t >= a) & (rms_t < b)
        fa = np.searchsorted(beat_times, a)
        fb = max(fa + 1, np.searchsorted(beat_times, b))
        out.append({"index": i, "start_s": round(a, 3), "end_s": round(b, 3),
                    "energy": float(rms[m].mean()) if m.any() else 0.0,
                    "_vec": sync[:, fa:fb].mean(axis=1) if fb <= sync.shape[1] else sync[:, -1]})
    return _label_sections(out, duration)


def _label_sections(secs: list[dict], duration: float) -> list[dict]:
    if not secs:
        return secs
    e = np.array([s["energy"] for s in secs])
    en = (e - e.min()) / (e.max() - e.min() + 1e-9)
    # repetition: cosine similarity of section feature means
    V = np.stack([s["_vec"] / (np.linalg.norm(s["_vec"]) + 1e-9) for s in secs])
    sim = V @ V.T
    np.fill_diagonal(sim, 0)
    group, gid = [-1] * len(secs), 0
    for i in range(len(secs)):
        if group[i] < 0:
            group[i] = gid
            for j in range(i + 1, len(secs)):
                if group[j] < 0 and sim[i, j] > 0.97:
                    group[j] = gid
            gid += 1
    hi = np.median(en) + 0.15
    med_len = float(np.median([s["end_s"] - s["start_s"] for s in secs]))
    for i, s in enumerate(secs):
        s["energy_norm"] = round(float(en[i]), 3)
        s["group"] = chr(ord("A") + group[i] % 26)
        if i == 0 and (s["end_s"] - s["start_s"]) < 25 and en[i] < 0.5:
            label = "intro"
        elif i == len(secs) - 1 and en[i] < 0.6:
            label = "outro"
        elif en[i] >= hi:
            label = "chorus"
        elif (0 < i < len(secs) - 1 and en[i - 1] < en[i] < en[i + 1] and en[i + 1] >= hi
              and (s["end_s"] - s["start_s"]) <= 0.6 * med_len):
            label = "pre-chorus"
        else:
            label = "verse"
        s["label"] = label
        s["label_source"] = "auto"
        del s["_vec"]
    # number repeated labels: verse 1, verse 2 ...
    counts: dict[str, int] = {}
    for s in secs:
        counts[s["label"]] = counts.get(s["label"], 0) + 1
        s["name"] = f"{s['label']} {counts[s['label']]}" if s["label"] not in ("intro", "outro") else s["label"]
    return secs


def vocal_phrases(y, sr, *, min_gap_s: float = 0.35, min_len_s: float = 0.6, stem: bool = False):
    """Detect sung phrases from mid-band harmonic energy (or a vocal stem)."""
    import librosa

    if not stem:
        y, _ = librosa.effects.hpss(y, margin=2.0)
    S = np.abs(librosa.stft(y, hop_length=HOP))
    freqs = librosa.fft_frequencies(sr=sr)
    band = (freqs >= 250) & (freqs <= 3500)
    e = librosa.amplitude_to_db(S[band].mean(axis=0) + 1e-9)
    e = np.convolve(e, np.ones(9) / 9, mode="same")
    thr = np.percentile(e, 60 if not stem else 35)
    active = e > thr
    t = librosa.frames_to_time(np.arange(len(e)), sr=sr, hop_length=HOP)
    phrases, start = [], None
    for i, a in enumerate(active):
        if a and start is None:
            start = t[i]
        elif not a and start is not None:
            phrases.append([start, t[i]])
            start = None
    if start is not None:
        phrases.append([start, t[-1]])
    merged = []
    for p in phrases:
        if merged and p[0] - merged[-1][1] < min_gap_s:
            merged[-1][1] = p[1]
        else:
            merged.append(p)
    return [{"start_s": round(a, 3), "end_s": round(b, 3), "source": "stem" if stem else "mix-estimate"}
            for a, b in merged if b - a >= min_len_s]


def analyse(master: Path, *, beats_per_bar: int = 4, downbeat_offset: int | None = None,
            n_sections: int | None = None, start_bpm: float | None = None,
            vocal_stem: Path | None = None, fixed_grid: bool = True) -> dict:
    import librosa

    y, sr = _load(master)
    duration = float(librosa.get_duration(y=y, sr=sr))
    tempo, beat_frames, beat_times, onset_env = beats_and_tempo(y, sr, start_bpm=start_bpm)
    if len(beat_times) < beats_per_bar * 2:
        raise RuntimeError("Too few beats detected - is the file silent or arrhythmic? Use --start-bpm.")
    grid_mode = "dynamic"
    if fixed_grid:
        fit = fit_grid(beat_times, duration)
        if fit is not None:
            beat_times, tempo = refine_grid(onset_env, sr, 60.0 / fit[1], duration)
            beat_frames = librosa.time_to_frames(beat_times, sr=sr, hop_length=HOP)
            grid_mode = "fixed"
    db = downbeats(y, sr, beat_frames, onset_env, beats_per_bar, downbeat_offset)

    # bars: downbeats every beats_per_bar from the first detected downbeat
    bar_idx = list(range(db, len(beat_times), beats_per_bar))
    bar_times = beat_times[bar_idx]
    # extrapolate a pickup bar if the song starts well before the first downbeat
    if bar_times[0] > 0.5:
        bar_len = float(np.median(np.diff(bar_times)))
        pre = bar_times[0] - bar_len
        if pre > -bar_len * 0.5:
            bar_times = np.concatenate([[max(0.0, pre)], bar_times])

    # per-beat energy (0-1) for pacing
    rms = librosa.feature.rms(y=y, hop_length=HOP)[0]
    beat_energy = _norm(rms[np.clip(beat_frames, 0, len(rms) - 1)])
    beats = [{"i": i, "t": round(float(t), 3), "bar": int(np.searchsorted(bar_times, t + 1e-3)) - 1,
              "downbeat": bool(i in set(bar_idx)), "energy": round(float(beat_energy[i]), 3)}
             for i, t in enumerate(beat_times)]

    # strong onsets (accents/hits) for optional flash/whip cuts
    peaks = librosa.util.peak_pick(onset_env, pre_max=7, post_max=7, pre_avg=20, post_avg=20, delta=0.5, wait=10)
    strong = _norm(onset_env)[peaks]
    accents = [round(float(t), 3) for t, s in zip(librosa.frames_to_time(peaks, sr=sr, hop_length=HOP), strong)
               if s > 0.8]

    secs = sections(y, sr, beat_frames, bar_times, n_sections=n_sections)
    if vocal_stem:
        ys, _ = _load(vocal_stem, sr)
        phrases = vocal_phrases(ys, sr, stem=True)
    else:
        phrases = vocal_phrases(y, sr)

    return {
        "version": 1,
        "duration_s": round(duration, 3),
        "analysis_sr": sr,
        "tempo_bpm": round(tempo, 2),
        "beat_grid": grid_mode,
        "beats_per_bar": beats_per_bar,
        "seconds_per_beat": round(60.0 / tempo, 4),
        "seconds_per_bar": round(60.0 / tempo * beats_per_bar, 4),
        "first_downbeat_beat_index": db,
        "beats": beats,
        "bars": [round(float(t), 3) for t in bar_times],
        "accents": accents,
        "sections": secs,
        "vocal_phrases": phrases,
        "notes": [
            "Section labels are automatic guesses: rename at Gate 1.",
            "Vocal phrases are estimated from the full mix unless a vocal stem was supplied.",
        ],
    }
