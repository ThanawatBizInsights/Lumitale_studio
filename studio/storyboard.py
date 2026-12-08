"""Storyboard generation: analysis + lyrics + bible -> scenes with exact timestamps.

A *scene* is one continuous shot on the timeline and, unless it reuses other
footage, one generation. Scene edges sit on bar lines, so every cut lands on
a downbeat. The generator writes a complete, valid draft; the director then
edits ``storyboard.json`` (or asks Claude to) before Gate 1.

Strategies
----------
narrative    Seedance 2.5, reference images + audio reference segment.
performance  Creatify Aurora 2 (image + vocal segment -> singing take).
             Sync 3 is the fallback for re-lipsyncing an existing clip.
still        One Seedream keyframe animated in Remotion (Ken Burns/parallax).
             ~100 credits instead of ~14,000: the main credit-saving lever.
reuse        Re-uses footage of another scene (repeated chorus with identical
             lyrics, or a cutaway from a longer take). Zero credits.
"""
from __future__ import annotations

import math
from copy import deepcopy

from . import prompts

DEFAULT_POLICY = {
    "section_strategy": {
        "intro": "still", "verse": "narrative", "pre-chorus": "narrative", "chorus": "performance",
        "bridge": "narrative", "instrumental": "narrative", "outro": "still",
    },
    "min_shot_s": 3.5,
    "max_shot_s": 12.0,
    "bars_per_shot": {"low": 4, "mid": 2, "high": 2},
    "handle_s": 0.0,
    "narrative_model": "bytedance-seedance-v2.5",
    "draft_model": "bytedance-seedance-v2.5-flash",
    "performance_model": "creatify-aurora-2",
    "still_model": "bytedance-seedream-5.5",
    "resolution": "720p",
    "aspect_ratio": "16:9",
    "audio_reference_for_narrative": True,
    "reuse_repeated_performance": True,
    "fps": 30,
}

SHOT_GRAMMAR = {
    "low": {"framing": ["wide establishing shot", "medium shot", "close-up"],
            "camera": ["slow push-in", "gentle lateral dolly", "locked-off, subtle breathing handheld"]},
    "mid": {"framing": ["medium shot", "medium close-up", "wide shot", "over-the-shoulder shot"],
            "camera": ["slow tracking shot", "dolly-in", "gentle orbit", "crane down"]},
    "high": {"framing": ["medium close-up", "low-angle wide shot", "close-up", "wide shot"],
             "camera": ["handheld orbit", "fast push-in", "crane up", "sweeping tracking shot"]},
}

EMOTION_BY_ENERGY = {"low": "intimate, wistful", "mid": "hopeful, building", "high": "euphoric, cathartic"}


def _band(e: float) -> str:
    return "low" if e < 0.35 else ("mid" if e < 0.7 else "high")


def _bars_in(analysis: dict, a: float, b: float) -> list[float]:
    bars = [t for t in analysis["bars"] if a - 1e-3 <= t < b - 1e-3]
    if not bars or bars[0] > a + 1e-3:
        bars = [a] + bars
    return bars


def _split_section(analysis: dict, sec: dict, policy: dict) -> list[tuple[float, float]]:
    band = _band(sec["energy_norm"])
    spb = analysis["seconds_per_bar"]
    n = policy["bars_per_shot"][band]
    while n * spb < policy["min_shot_s"]:
        n *= 2
    while n > 1 and n * spb > policy["max_shot_s"]:
        n //= 2
    bars = _bars_in(analysis, sec["start_s"], sec["end_s"])
    cuts = bars[::n] + [sec["end_s"]]
    shots = [(a, b) for a, b in zip(cuts, cuts[1:]) if b - a > 1e-3]
    # merge a short tail into the previous shot
    if len(shots) > 1 and shots[-1][1] - shots[-1][0] < policy["min_shot_s"] * 0.6:
        tail = shots.pop()
        shots[-1] = (shots[-1][0], tail[1])
    return shots


def _lyrics_in(lines: list[dict], a: float, b: float) -> list[dict]:
    out = []
    for l in lines:
        s, e = l.get("start_s"), l.get("end_s")
        if s is None:
            continue
        e = e if e is not None else s + 3
        overlap = min(b, e) - max(a, s)
        if overlap > 0.25 * max(0.01, e - s) or (a <= s < b):
            out.append(l)
    return out


def _transition(prev_sec: dict | None, sec: dict, first_in_section: bool) -> dict:
    if prev_sec is None:
        return {"type": "fade_in", "frames": 15}
    if not first_in_section:
        return {"type": "cut", "frames": 0}
    if sec["energy_norm"] - prev_sec["energy_norm"] > 0.25:
        return {"type": "flash", "frames": 4}
    if prev_sec["energy_norm"] - sec["energy_norm"] > 0.25:
        return {"type": "crossfade", "frames": 12}
    return {"type": "cut", "frames": 0}


def build(analysis: dict, lyrics: list[dict], bible: dict, project_cfg: dict) -> dict:
    policy = {**DEFAULT_POLICY, **project_cfg.get("policy", {})}
    arc = bible.get("story", {}).get("arc", {})
    chars = bible.get("characters", [])
    envs = bible.get("environments", [])
    lead = chars[0]["id"] if chars else None
    scenes: list[dict] = []
    prev_sec = None
    perf_by_text: dict[str, str] = {}
    n = 0

    for sec in analysis["sections"]:
        band = _band(sec["energy_norm"])
        strategy = policy["section_strategy"].get(sec["label"], "narrative")
        beat = arc.get(sec["name"]) or arc.get(sec["label"]) or {}
        env_id = beat.get("environment") or (envs[sec["index"] % len(envs)]["id"] if envs else None)
        grammar = SHOT_GRAMMAR[band]
        for k, (a, b) in enumerate(_split_section(analysis, sec, policy)):
            n += 1
            sid = f"S{n:03d}"
            lyr = _lyrics_in(lyrics, a, b)
            lyric_text = " / ".join(l["text"] for l in lyr)
            scene_strategy = strategy
            if strategy == "performance" and not lyr:
                scene_strategy = "narrative"  # no vocal in this shot: nothing to lip-sync
            shot = {
                "framing": grammar["framing"][k % len(grammar["framing"])],
                "camera": grammar["camera"][k % len(grammar["camera"])],
                "action": (beat.get("actions") or [beat.get("action", "")])[k % max(1, len(beat.get("actions") or [1]))]
                or ("sings the line directly to camera" if scene_strategy == "performance"
                    else "TODO: describe one continuous action"),
            }
            scene = {
                "id": sid,
                "section": sec["name"],
                "section_label": sec["label"],
                "start_s": round(a, 3),
                "end_s": round(b, 3),
                "duration_s": round(b - a, 3),
                "start_frame": round(a * policy["fps"]),
                "end_frame": round(b * policy["fps"]),
                "bars": [i for i, t in enumerate(analysis["bars"]) if a - 1e-3 <= t < b - 1e-3],
                "energy": round(sec["energy_norm"], 3),
                "emotion": beat.get("emotion") or EMOTION_BY_ENERGY[band],
                "strategy": scene_strategy,
                "characters": beat.get("characters") or ([lead] if lead else []),
                "environment": env_id,
                "lyrics": lyric_text,
                "lyric_lines": [{"text": l["text"], "start_s": l["start_s"], "end_s": l.get("end_s"),
                                 "timing_source": l.get("timing_source")} for l in lyr],
                "shot": shot,
                "transition_in": _transition(prev_sec, sec, k == 0),
                "status": "planned",
                "approved_generation_id": None,
                "reel": {"mode": "crop" if scene_strategy == "performance" else "letterbox",
                         "focus_x": 0.5, "focus_y": 0.45, "vertical_generation": False},
                "notes": "",
            }
            if (scene_strategy == "performance" and policy["reuse_repeated_performance"]
                    and lyric_text and lyric_text in perf_by_text):
                scene["strategy"] = "reuse"
                scene["reuse"] = {"scene_id": perf_by_text[lyric_text], "offset_s": 0.0,
                                  "reason": "identical lyric line in a repeated section"}
            elif scene_strategy == "performance" and lyric_text:
                perf_by_text[lyric_text] = sid
            scene["generation"] = _generation_spec(scene, policy)
            scene["prompt"], scene["negative_prompt"] = prompts.compose(scene, bible, analysis)
            scenes.append(scene)
        prev_sec = sec

    if scenes:
        scenes[-1]["transition_out"] = {"type": "fade_out", "frames": 30}

    return {
        "version": 1,
        "project_id": project_cfg.get("project_id"),
        "title": project_cfg.get("title"),
        "fps": policy["fps"],
        "song": {k: project_cfg.get("song", {}).get(k) for k in ("master", "sha256", "duration_s", "sample_rate")}
        | {"tempo_bpm": analysis["tempo_bpm"], "beats_per_bar": analysis["beats_per_bar"],
           "seconds_per_bar": analysis["seconds_per_bar"]},
        "policy": policy,
        "sections": [{k: s[k] for k in ("name", "label", "start_s", "end_s", "energy_norm", "group")}
                     for s in analysis["sections"]],
        "scenes": scenes,
    }


def _generation_spec(scene: dict, policy: dict) -> dict:
    strat = scene["strategy"]
    h = policy["handle_s"]
    if strat == "reuse":
        return {"model_id": None, "credits_basis": 0}
    if strat == "still":
        return {"model_id": policy["still_model"], "node_type": "image-generation",
                "model_parameters": {"aspect_ratio": policy["aspect_ratio"]}, "needs_audio_ref": False,
                "motion": "ken_burns", "reference_images": []}
    gen_start = max(0.0, scene["start_s"] - h)
    if strat == "performance":
        dur = scene["end_s"] + h - gen_start  # Aurora output length == audio length
        return {"model_id": policy["performance_model"], "node_type": "video-generation",
                "model_parameters": {"resolution": policy["resolution"]},
                "gen_start_s": round(gen_start, 3), "gen_duration_s": round(dur, 3),
                "needs_audio_ref": True, "audio_ref_kind": "vocal_stem_preferred",
                "image_ref": None, "fallback_model_id": "sync-lipsync-v3"}
    # ceil with a 2-frame tolerance so a 4.001 s bar-grid shot is a 4 s generation, not 5 s
    dur = min(30, max(4, math.ceil(scene["end_s"] + h - gen_start - 0.07)))
    return {"model_id": policy["narrative_model"], "node_type": "video-generation",
            "model_parameters": {"aspect_ratio": policy["aspect_ratio"], "resolution": policy["resolution"],
                                 "duration_secs": dur, "generate_audio": True},
            "gen_start_s": round(gen_start, 3), "gen_duration_s": dur,
            "needs_audio_ref": bool(policy["audio_reference_for_narrative"]),
            "reference_images": [], "start_frame": None, "end_frame": None}


def apply_budget(sb: dict, budget_credits: float, cost_fn) -> list[str]:
    """Downgrade the lowest-energy narrative scenes to stills until the plan fits the budget.

    Returns the ids of the scenes that were changed. Performance scenes are
    kept (lip-sync is the hardest thing to fake) and so are approved scenes.
    """
    changed = []
    candidates = sorted((s for s in sb["scenes"] if s["strategy"] == "narrative" and s["status"] != "approved"),
                        key=lambda s: (s["energy"], -s["duration_s"]))
    for s in candidates:
        if cost_fn(sb)["total_credits"] <= budget_credits:
            break
        s["strategy"] = "still"
        s["generation"] = _generation_spec(s, sb["policy"])
        s["notes"] = (s.get("notes", "") + " [downgraded to still by budget]").strip()
        changed.append(s["id"])
    return changed


def experiment_window(sb: dict, start_s: float | None = None, length_s: float = 15.0) -> dict:
    """Build the Gate 4 test storyboard: a ~15 s bar-aligned window.

    By default it straddles the first verse->chorus change, so one test covers
    a narrative (Seedance) shot, a singing (Aurora) shot, a beat-synced
    transition and the energy lift, which is what the experiment must prove.
    """
    if start_s is None:
        chorus = next((s for s in sb["sections"] if s["label"] == "chorus"), sb["sections"][0])
        before = [s for s in sb["scenes"] if s["end_s"] <= chorus["start_s"] + 1e-3
                  and s["start_s"] >= chorus["start_s"] - length_s / 2 - 1e-3]
        start_s = before[0]["start_s"] if before else chorus["start_s"]
    picked = [deepcopy(s) for s in sb["scenes"]
              if s["end_s"] > start_s + 1e-3 and s["start_s"] < start_s + length_s - 1e-3]
    # a reuse scene whose source is outside the window must be generated here instead
    ids = {s["id"] for s in picked}
    for s in picked:
        if s["strategy"] == "reuse" and s["reuse"]["scene_id"] not in ids:
            src = next(x for x in sb["scenes"] if x["id"] == s["reuse"]["scene_id"])
            s["strategy"], s["generation"] = src["strategy"], deepcopy(src["generation"])
            s.pop("reuse")
    exp = deepcopy(sb)
    exp["scenes"] = picked
    exp["experiment"] = {"start_s": picked[0]["start_s"] if picked else start_s,
                         "end_s": picked[-1]["end_s"] if picked else start_s + length_s}
    return exp
