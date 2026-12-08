"""Master import, integrity checks and FFmpeg audio-reference segments.

The master WAV is copied once into ``audio/master/``, hashed, and made
read-only. Nothing in the pipeline ever writes to it: segments are new files,
and the final render muxes the untouched master back in.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

from .project import Project


# --------------------------------------------------------------------------
# ffprobe / ffmpeg helpers
# --------------------------------------------------------------------------
def ffprobe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout
    return json.loads(out)


def audio_info(path: Path) -> dict:
    info = ffprobe(path)
    stream = next(s for s in info["streams"] if s["codec_type"] == "audio")
    return {
        "codec": stream["codec_name"],
        "sample_rate": int(stream["sample_rate"]),
        "channels": int(stream["channels"]),
        "bits_per_sample": int(stream.get("bits_per_raw_sample") or stream.get("bits_per_sample") or 0),
        "duration_s": float(info["format"]["duration"]),
    }


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_ffmpeg(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


# --------------------------------------------------------------------------
# import / verify
# --------------------------------------------------------------------------
def import_master(project: Project, src: Path, lyrics: Path | None = None) -> dict:
    src = Path(src)
    if not src.exists():
        raise FileNotFoundError(src)
    info = audio_info(src)
    if info["codec"] not in {"pcm_s16le", "pcm_s24le", "pcm_s32le", "pcm_f32le", "flac"}:
        raise ValueError(
            f"Master must be lossless (WAV/FLAC); got {info['codec']}. Export a WAV master from your DAW."
        )
    project.master_dir.mkdir(parents=True, exist_ok=True)
    dest = project.master_dir / src.name
    if dest.exists():
        os.chmod(dest, stat.S_IRUSR | stat.S_IWUSR)
    shutil.copy2(src, dest)
    os.chmod(dest, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)  # read-only

    cfg = project.config()
    cfg.setdefault("song", {})
    cfg["song"].update(
        master=str(dest.relative_to(project.root)),
        sha256=sha256(dest),
        **info,
    )
    if lyrics:
        project.lyrics_dir.mkdir(parents=True, exist_ok=True)
        ldest = project.lyrics_dir / Path(lyrics).name
        shutil.copy2(lyrics, ldest)
        cfg["song"]["lyrics"] = str(ldest.relative_to(project.root))
    project.save_config(cfg)
    return cfg["song"]


def verify_master(project: Project) -> bool:
    """True when the master on disk still matches the hash recorded at import."""
    cfg = project.config()["song"]
    return sha256(project.root / cfg["master"]) == cfg["sha256"]


# --------------------------------------------------------------------------
# segments
# --------------------------------------------------------------------------
def cut_segment(master: Path, out: Path, start_s: float, end_s: float, *, sample_rate: int | None = None,
                fade_ms: int = 0) -> Path:
    """Sample-accurate cut (decoded, not stream-copied) into a new PCM WAV."""
    out.parent.mkdir(parents=True, exist_ok=True)
    dur = max(0.0, end_s - start_s)
    args = ["-ss", f"{start_s:.6f}", "-t", f"{dur:.6f}", "-i", str(master)]
    filters = []
    if fade_ms:
        f = fade_ms / 1000
        filters.append(f"afade=t=in:st=0:d={f},afade=t=out:st={max(0.0, dur - f):.6f}:d={f}")
    if filters:
        args += ["-af", ",".join(filters)]
    if sample_rate:
        args += ["-ar", str(sample_rate)]
    args += ["-c:a", "pcm_s16le", str(out)]
    run_ffmpeg(args)
    return out


def cut_scene_segments(project: Project, *, handle_s: float = 0.0, fade_ms: int = 10) -> list[dict]:
    """Write one audio reference per scene that needs one.

    The reference covers exactly the *generated* window of the scene
    (``generation.gen_start_s`` .. ``gen_start_s + gen_duration_s``) so the model
    choreographs to the same audio the editor will later lay under it.
    """
    sb = project.storyboard()
    master = project.master_path()
    duration = project.config()["song"]["duration_s"]
    written = []
    for scene in sb["scenes"]:
        gen = scene.get("generation", {})
        if not gen.get("needs_audio_ref"):
            continue
        start = max(0.0, gen["gen_start_s"] - handle_s)
        end = min(duration, gen["gen_start_s"] + gen["gen_duration_s"] + handle_s)
        out = project.segments_dir / f"{scene['id']}.wav"
        cut_segment(master, out, start, end, fade_ms=fade_ms)
        gen["audio_ref"] = str(out.relative_to(project.root))
        gen["audio_ref_window_s"] = [round(start, 3), round(end, 3)]
        written.append({"scene": scene["id"], "file": gen["audio_ref"], "start_s": start, "end_s": end})
    project.save_storyboard(sb)
    return written
