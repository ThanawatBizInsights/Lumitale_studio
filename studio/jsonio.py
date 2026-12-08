"""Small JSON helpers: atomic writes and schema validation."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .config import SCHEMA_DIR


def read_json(path: Path) -> Any:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: Path, data: Any) -> None:
    """Write atomically so an interrupted run never leaves a half-written storyboard."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def validate(data: Any, schema_name: str) -> None:
    """Validate against schemas/<schema_name>.schema.json (no-op if jsonschema is missing)."""
    try:
        import jsonschema
    except ImportError:  # pragma: no cover
        return
    schema = read_json(SCHEMA_DIR / f"{schema_name}.schema.json")
    jsonschema.validate(data, schema)
