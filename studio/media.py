"""Clip intake: keep the raw download, make a clean, silent, CFR copy for editing."""
from __future__ import annotations

import shutil
from pathlib import Path

from .audio import ffprobe, run_ffmpeg
from .project import Project


def probe_video(path: Path) -> dict:
    info = ffprobe(path)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = [s for s in info["streams"] if s["codec_type"] == "audio"]
    num, den = (v.get("r_frame_rate", "0/1").split("/") if v else ("0", "1"))
    return {"width": int(v["width"]) if v else 0, "height": int(v["height"]) if v else 0,
            "fps": float(num) / float(den or 1), "duration_s": float(info["format"].get("duration", 0)),
            "has_audio": bool(a), "codec": v["codec_name"] if v else None}


def clean_clip(src: Path, dest: Path, fps: int = 30) -> Path:
    """Remove generated audio and conform to constant frame rate H.264 for frame-accurate editing."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(["-i", str(src), "-an", "-map", "0:v:0", "-vf", f"fps={fps},format=yuv420p",
                "-c:v", "libx264", "-preset", "medium", "-crf", "14", "-movflags", "+faststart", str(dest)])
    return dest


def clean_still(src: Path, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    return dest


def add_take(project: Project, scene_id: str, src: Path, fps: int = 30) -> dict:
    """Copy a downloaded generation into the project and make its clean edit copy."""
    src = Path(src)
    raw_dir = project.clips_raw
    raw_dir.mkdir(parents=True, exist_ok=True)
    n = len(list(raw_dir.glob(f"{scene_id}_t*"))) + 1
    raw = raw_dir / f"{scene_id}_t{n}{src.suffix.lower()}"
    shutil.copy2(src, raw)
    if src.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
        clean = clean_still(raw, project.clips_clean / raw.name)
        meta = {"kind": "still"}
    else:
        clean = clean_clip(raw, project.clips_clean / f"{scene_id}_t{n}.mp4", fps)
        meta = {"kind": "video", **probe_video(clean)}
        assert not meta["has_audio"], "clean clip still has an audio stream"
    return {"raw": str(raw.relative_to(project.root)), "clean": str(clean.relative_to(project.root)),
            "take": n, **meta}
