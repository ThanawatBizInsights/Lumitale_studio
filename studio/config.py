"""Paths, environment and the verified model rate card."""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = REPO_ROOT / "config"
SCHEMA_DIR = REPO_ROOT / "schemas"
PROJECTS_DIR = Path(os.environ.get("LUMITALE_PROJECTS_DIR", REPO_ROOT / "projects"))
TEMPLATE_PROJECT = REPO_ROOT / "projects" / "_template"
REMOTION_DIR = REPO_ROOT / "remotion"


def env(name: str, default: str | None = None, required: bool = False) -> str | None:
    """Read a setting from the environment. Credentials are never read from files in the repo."""
    value = os.environ.get(name, default)
    if required and not value:
        raise RuntimeError(
            f"Environment variable {name} is not set. Copy .env.example to .env, fill it in, "
            f"and load it (e.g. `set -a; source .env; set +a`)."
        )
    return value


@lru_cache(maxsize=1)
def models() -> dict:
    with open(CONFIG_DIR / "models.json", encoding="utf-8") as fh:
        return json.load(fh)["models"]


def model(model_id: str) -> dict:
    try:
        return models()[model_id]
    except KeyError as exc:
        raise KeyError(
            f"Model {model_id!r} is not in config/models.json. Verify it with the MCP "
            f"(creative_get_model_schema) and add it before use."
        ) from exc
