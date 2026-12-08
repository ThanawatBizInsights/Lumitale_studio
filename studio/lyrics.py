"""Lyrics parsing and alignment to detected vocal phrases.

Accepted inputs
---------------
* ``.lrc``  - ``[mm:ss.xx] line`` timestamps (exact; preferred).
* ``.txt``  - plain lines, optional ``[Verse 1]`` / ``[Chorus]`` headers.
* ``.json`` - ElevenLabs Scribe output with word timestamps
              (``{"words": [{"text","start","end"}, ...]}``).

Plain text has no timing, so lines are assigned to detected vocal phrases in
order. That alignment is a *proposal* and is flagged ``timing_source:
"estimated"`` for review at Gate 1.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

LRC_RE = re.compile(r"^\[(\d+):(\d+(?:\.\d+)?)\]\s*(.*)$")
HEADER_RE = re.compile(r"^\[([A-Za-z][^\]]*)\]\s*$")


def parse(path: Path) -> list[dict]:
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return _parse_scribe(json.loads(text))
    if path.suffix.lower() == ".lrc" or any(LRC_RE.match(l.strip()) for l in text.splitlines()[:10]):
        return _parse_lrc(text)
    return _parse_plain(text)


def _parse_lrc(text: str) -> list[dict]:
    lines = []
    for raw in text.splitlines():
        m = LRC_RE.match(raw.strip())
        if not m:
            continue
        start = int(m.group(1)) * 60 + float(m.group(2))
        lines.append({"text": m.group(3).strip(), "start_s": round(start, 3), "section_hint": None})
    lines = [l for l in lines if l["text"]]
    for a, b in zip(lines, lines[1:]):
        a["end_s"] = b["start_s"]
    if lines:
        lines[-1]["end_s"] = None  # closed by the phrase detector or song end
    for l in lines:
        l["timing_source"] = "lrc"
    return lines


def _parse_plain(text: str) -> list[dict]:
    lines, section = [], None
    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            continue
        m = HEADER_RE.match(s)
        if m:
            section = m.group(1).strip().lower()
            continue
        lines.append({"text": s, "section_hint": section, "start_s": None, "end_s": None,
                      "timing_source": "none"})
    return lines


def _parse_scribe(data: dict) -> list[dict]:
    """Group Scribe words into lines at pauses > 0.6 s or line breaks."""
    words = [w for w in data.get("words", []) if w.get("type", "word") == "word"]
    lines, cur = [], []
    for w in words:
        if cur and (w["start"] - cur[-1]["end"] > 0.6):
            lines.append(cur)
            cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    return [{"text": " ".join(w["text"] for w in ln).strip(), "start_s": round(ln[0]["start"], 3),
             "end_s": round(ln[-1]["end"], 3), "section_hint": None, "timing_source": "scribe",
             "words": [{"t": w["text"], "s": w["start"], "e": w["end"]} for w in ln]} for ln in lines]


def align_to_phrases(lines: list[dict], phrases: list[dict]) -> list[dict]:
    """Give untimed lines the timing of detected vocal phrases, in order.

    If there are more phrases than lines, the extra phrases (ad-libs, repeats)
    stay unassigned; if there are more lines than phrases, the longest phrases
    are split evenly. The result is always marked ``estimated``.
    """
    if not lines or all(l.get("start_s") is not None for l in lines):
        return lines
    phrases = [dict(p) for p in phrases]
    while len(phrases) < len(lines) and phrases:
        i = max(range(len(phrases)), key=lambda k: phrases[k]["end_s"] - phrases[k]["start_s"])
        p = phrases.pop(i)
        mid = (p["start_s"] + p["end_s"]) / 2
        phrases[i:i] = [{"start_s": p["start_s"], "end_s": mid}, {"start_s": mid, "end_s": p["end_s"]}]
    out = []
    for line, ph in zip(lines, phrases):
        out.append({**line, "start_s": round(ph["start_s"], 3), "end_s": round(ph["end_s"], 3),
                    "timing_source": "estimated"})
    for line in lines[len(out):]:
        out.append({**line, "timing_source": "unaligned"})
    return out


def close_open_lines(lines: list[dict], phrases: list[dict], song_end: float) -> list[dict]:
    """For LRC, end each line at the end of the vocal phrase it starts in (not at the next line)."""
    for l in lines:
        if l.get("start_s") is None:
            continue
        ph = next((p for p in phrases if p["start_s"] - 0.3 <= l["start_s"] <= p["end_s"]), None)
        hard_end = l.get("end_s") or song_end
        if ph:
            l["end_s"] = round(min(hard_end, ph["end_s"]), 3)
        elif l.get("end_s") is None:
            l["end_s"] = round(min(song_end, l["start_s"] + 4.0), 3)
    return lines
