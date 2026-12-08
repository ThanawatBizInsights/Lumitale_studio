"""A production project: one song, one folder, one source of truth."""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from .config import PROJECTS_DIR, TEMPLATE_PROJECT
from .jsonio import read_json, write_json


@dataclass(frozen=True)
class Project:
    root: Path

    # ---- locations -------------------------------------------------------
    @property
    def id(self) -> str:
        return self.root.name

    @property
    def config_path(self) -> Path:
        return self.root / "project.json"

    @property
    def audio_dir(self) -> Path:
        return self.root / "audio"

    @property
    def master_dir(self) -> Path:
        return self.audio_dir / "master"

    @property
    def lyrics_dir(self) -> Path:
        return self.root / "lyrics"

    @property
    def bible_dir(self) -> Path:
        return self.root / "bible"

    @property
    def storyboard_dir(self) -> Path:
        return self.root / "storyboard"

    @property
    def analysis_path(self) -> Path:
        return self.storyboard_dir / "analysis.json"

    @property
    def storyboard_path(self) -> Path:
        return self.storyboard_dir / "storyboard.json"

    @property
    def segments_dir(self) -> Path:
        return self.root / "segments"

    @property
    def clips_raw(self) -> Path:
        return self.root / "clips" / "raw"

    @property
    def clips_clean(self) -> Path:
        return self.root / "clips" / "clean"

    @property
    def ledger_dir(self) -> Path:
        return self.root / "ledger"

    @property
    def jobs_dir(self) -> Path:
        return self.root / "jobs"

    @property
    def renders_dir(self) -> Path:
        return self.root / "renders"

    # ---- config ----------------------------------------------------------
    def config(self) -> dict:
        return read_json(self.config_path)

    def save_config(self, cfg: dict) -> None:
        write_json(self.config_path, cfg)

    def master_path(self) -> Path:
        cfg = self.config()
        rel = cfg.get("song", {}).get("master")
        if not rel:
            raise FileNotFoundError("No master imported yet. Run `lumitale import-audio`.")
        return self.root / rel

    def storyboard(self) -> dict:
        return read_json(self.storyboard_path)

    def save_storyboard(self, sb: dict) -> None:
        from .jsonio import validate

        validate(sb, "storyboard")
        write_json(self.storyboard_path, sb)

    # ---- lifecycle -------------------------------------------------------
    @classmethod
    def open(cls, name_or_path: str | Path) -> "Project":
        p = Path(name_or_path)
        if not p.is_absolute() and not p.exists():
            p = PROJECTS_DIR / str(name_or_path)
        if not (p / "project.json").exists():
            raise FileNotFoundError(f"No project at {p} (missing project.json). Run `lumitale new`.")
        return cls(p.resolve())

    @classmethod
    def create(cls, name: str, title: str | None = None) -> "Project":
        dest = PROJECTS_DIR / name
        if dest.exists():
            raise FileExistsError(f"Project {dest} already exists")
        shutil.copytree(TEMPLATE_PROJECT, dest)
        proj = cls(dest.resolve())
        cfg = proj.config()
        cfg["project_id"] = name
        cfg["title"] = title or name
        proj.save_config(cfg)
        return proj
