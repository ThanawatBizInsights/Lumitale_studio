"""Scene prompt assembly from the approved character/environment bible.

Rules baked in (from the verified model guides, creative_get_model_guide):
* Seedance: ``[shot] + [subject] + [action] + [environment/lighting] + [style]``;
  with reference images, describe the *motion*, not the look, and add
  consistency language. One continuous action per clip. Negatives work.
* Aurora: describe the visual context and performance only, never the words
  sung (they come from the audio).
* Seedream stills: full visual description; they become start frames and
  Ken Burns plates, so the composition must hold up as a still.
"""
from __future__ import annotations

CONSISTENCY = ("Maintain exact appearance from the reference images; consistent character throughout, "
               "no deformation or drift.")
BASE_NEGATIVE = ["no text", "no subtitles", "no watermark", "no logos", "no extra fingers",
                 "no distortion", "no stretching", "no morphing faces"]


def _by_id(items: list[dict], ids) -> list[dict]:
    ids = [ids] if isinstance(ids, str) else (ids or [])
    return [i for i in items if i.get("id") in ids]


def _tempo_feel(bpm: float) -> str:
    if bpm < 80:
        return "slow, flowing"
    if bpm < 110:
        return "steady, mid-tempo"
    if bpm < 135:
        return "driving"
    return "fast, energetic"


def compose(scene: dict, bible: dict, analysis: dict) -> tuple[str, str]:
    style = bible.get("style", {})
    chars = _by_id(bible.get("characters", []), scene.get("characters"))
    env = (_by_id(bible.get("environments", []), scene.get("environment")) or [{}])[0]
    shot = scene["shot"]
    who = " and ".join(c.get("name", c["id"]) for c in chars) or "the subject"
    style_line = ", ".join(v for v in (style.get("look"), style.get("palette"), style.get("lens")) if v)
    lighting = env.get("lighting") or style.get("lighting", "")
    negative = ", ".join(BASE_NEGATIVE + style.get("negative", []))
    strat = scene["strategy"]

    if strat == "performance":
        prompt = (
            f"{shot['framing'].capitalize()}, cinematic music-video performance. {who} sings with "
            f"{scene['emotion']} emotion, natural breathing, expressive eyes, subtle head movement on the beat. "
            f"{env.get('description', '')} {lighting}. {style_line}. Body steady, hands mostly below frame."
        )
    elif strat == "still":
        ident = "; ".join(f"{c.get('name', c['id'])}: {c.get('identity', '')} {c.get('wardrobe', '')}".strip()
                          for c in chars)
        prompt = (
            f"Cinematic film still, {shot['framing']}. {ident}. {shot['action']}. "
            f"{env.get('description', '')} {lighting}. Mood: {scene['emotion']}. {style_line}. "
            f"Composition with depth layers for a slow parallax move."
        )
    elif strat == "reuse":
        prompt = f"(reuses footage of {scene.get('reuse', {}).get('scene_id')})"
    else:  # narrative
        cue = "; ".join(c.get("identity_cue", "") for c in chars if c.get("identity_cue"))
        prompt = (
            f"{shot['framing'].capitalize()}, {shot['camera']}. {who}{f' ({cue})' if cue else ''} "
            f"{shot['action']}. {env.get('description', '')} {lighting}. Mood: {scene['emotion']}. "
            f"Motion follows the {_tempo_feel(analysis['tempo_bpm'])} rhythm of the music. "
            f"{style_line}. {CONSISTENCY}"
        )
    return " ".join(prompt.split()), negative
