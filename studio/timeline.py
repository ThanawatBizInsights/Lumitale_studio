"""Export the storyboard as a Remotion timeline (frame-exact, master-audio driven).

Remotion reads ``remotion/public/<project>/timeline.json``. Media are copied
(hard-linked when possible) next to it, because Remotion serves only its
``public/`` folder. Scenes without approved footage become storyboard cards,
so the same composition doubles as a zero-cost animatic for Gate 1.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from .config import REMOTION_DIR
from .jsonio import read_json, write_json
from .project import Project


def _link(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        dest.unlink()
    try:
        os.link(src, dest)
    except OSError:
        shutil.copy2(src, dest)


def _best_take(scene: dict, use_unapproved: bool) -> dict | None:
    if scene.get("approved_file"):
        return {"file": scene["approved_file"], "approved": True}
    if use_unapproved:
        ok = [t for t in scene.get("takes", []) if t.get("status") == "succeeded" and t.get("file")]
        if ok:
            return {"file": ok[-1]["file"], "approved": False}
    return None


def export(project: Project, *, use_unapproved: bool = True, public_dir: Path | None = None) -> Path:
    sb = project.storyboard()
    analysis = read_json(project.analysis_path)
    fps = sb["fps"]
    pub = (public_dir or REMOTION_DIR / "public") / project.id
    pub.mkdir(parents=True, exist_ok=True)

    master = project.master_path()
    _link(master, pub / "master" / master.name)
    by_id = {s["id"]: s for s in sb["scenes"]}

    clips = []
    for s in sb["scenes"]:
        src_scene = by_id.get(s.get("reuse", {}).get("scene_id"), s) if s["strategy"] == "reuse" else s
        take = _best_take(src_scene, use_unapproved)
        src = kind = None
        trim = 0
        if take:
            p = project.root / take["file"]
            # prefer the clean (silent) copy
            name = Path(take["file"])
            for cand in (project.clips_clean / f"{name.stem}.mp4", project.clips_clean / name.name):
                if cand.exists():
                    p = cand
                    break
            rel = f"clips/{p.name}"
            _link(p, pub / rel)
            src = f"{project.id}/{rel}"
            kind = "still" if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} else "video"
            gen = src_scene.get("generation") or {}
            offset = s.get("reuse", {}).get("offset_s", 0.0) if s["strategy"] == "reuse" else 0.0
            trim = round((src_scene["start_s"] - (gen.get("gen_start_s") or src_scene["start_s"]) + offset) * fps)
        clips.append({
            "id": s["id"],
            "section": s["section"],
            "strategy": s["strategy"],
            "from": s["start_frame"],
            "durationInFrames": max(1, s["end_frame"] - s["start_frame"]),
            "src": src,
            "kind": kind or "placeholder",
            "approved": bool(take and take["approved"]),
            "trimBeforeFrames": max(0, trim),
            "transitionIn": s.get("transition_in", {"type": "cut", "frames": 0}),
            "transitionOut": s.get("transition_out"),
            "motion": (s.get("generation") or {}).get("motion"),
            "card": {"title": f"{s['id']} · {s['section']} · {s['strategy']}",
                     "shot": f"{s['shot']['framing']}, {s['shot']['camera']}", "action": s["shot"]["action"],
                     "prompt": s["prompt"][:400]},
            "reel": s.get("reel", {}),
        })

    lyrics = [{"text": l["text"], "from": round(l["start_s"] * fps), "to": round((l["end_s"] or l["start_s"] + 3) * fps)}
              for s in sb["scenes"] for l in s.get("lyric_lines", []) if l.get("start_s") is not None]
    # de-duplicate lines that span two scenes
    seen, uniq = set(), []
    for l in lyrics:
        key = (l["text"], l["from"])
        if key not in seen:
            seen.add(key)
            uniq.append(l)

    timeline = {
        "projectId": project.id,
        "title": sb.get("title"),
        "fps": fps,
        "durationInFrames": round(project.config()["song"]["duration_s"] * fps),
        "audio": f"{project.id}/master/{master.name}",
        "tempoBpm": analysis["tempo_bpm"],
        "beats": [round(b["t"] * fps) for b in analysis["beats"]],
        "bars": [round(t * fps) for t in analysis["bars"]],
        "sections": [{"name": s["name"], "from": round(s["start_s"] * fps), "to": round(s["end_s"] * fps)}
                     for s in sb["sections"]],
        "lyrics": uniq,
        "clips": clips,
    }
    out = pub / "timeline.json"
    write_json(out, timeline)
    return out
