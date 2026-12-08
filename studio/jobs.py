"""Job specs: the exact ElevenCreative calls for an approved batch.

A job spec is deliberately tool-agnostic. It is executed either
  (a) by an agent through the ElevenLabs MCP (see docs/WORKFLOW.md, "Run a batch"), or
  (b) by a person in the ElevenCreative web app (docs/MANUAL_FALLBACK.md).
Both paths finish with ``lumitale take add`` + ``lumitale ledger record``.
"""
from __future__ import annotations

from .jsonio import write_json
from .ledger import Ledger
from .project import Project


def _asset(cfg: dict, rel: str | None) -> dict | None:
    if not rel:
        return None
    reg = cfg.get("assets", {}).get(rel, {})
    return {"local": rel, "asset_id": reg.get("asset_id"), "uploaded": bool(reg.get("asset_id"))}


def scene_job(scene: dict, cfg: dict, bible: dict) -> dict | None:
    gen = scene.get("generation") or {}
    if scene["strategy"] == "reuse" or not gen.get("model_id"):
        return None
    inputs = []
    chars = {c["id"]: c for c in bible.get("characters", [])}
    envs = {e["id"]: e for e in bible.get("environments", [])}
    if scene["strategy"] == "performance":
        char = chars.get((scene.get("characters") or [None])[0], {})
        img = gen.get("image_ref") or char.get("performance_still")
        inputs.append({"port": "image", **(_asset(cfg, img) or {"local": None, "asset_id": None, "uploaded": False})})
        inputs.append({"port": "audio", **(_asset(cfg, gen.get("audio_ref")) or {"local": None, "asset_id": None,
                                                                                "uploaded": False})})
    else:
        refs = list(gen.get("reference_images") or [])
        if not refs:
            for cid in scene.get("characters") or []:
                refs += chars.get(cid, {}).get("refs", [])[:2]
            refs += envs.get(scene.get("environment"), {}).get("refs", [])[:1]
        port = "reference_images"
        for r in refs[:9]:
            inputs.append({"port": port, **_asset(cfg, r)})
        for port in ("start_frame", "end_frame"):
            if gen.get(port):
                inputs.append({"port": port, **_asset(cfg, gen[port])})
        if gen.get("needs_audio_ref") and gen.get("audio_ref"):
            inputs.append({"port": "reference_audios", **_asset(cfg, gen["audio_ref"])})
    prompt = scene["prompt"]
    if scene["strategy"] == "narrative" and scene.get("negative_prompt"):
        prompt += f" Avoid: {scene['negative_prompt']}."
    missing = [i["local"] or i["port"] for i in inputs if not i.get("uploaded")]
    return {
        "scene_id": scene["id"],
        "label": f"{scene['id']} {scene['section']} - {scene['strategy']}",
        "node_type": gen.get("node_type"),
        "model_id": gen["model_id"],
        "model_parameters": gen.get("model_parameters", {}),
        "prompt": prompt,
        "inputs": inputs,
        "missing_uploads": missing,
        "timeline": {"scene_start_s": scene["start_s"], "scene_end_s": scene["end_s"],
                     "gen_start_s": gen.get("gen_start_s"), "trim_in_s": round(scene["start_s"] - (gen.get("gen_start_s") or scene["start_s"]), 3)},
        "fallback_model_id": gen.get("fallback_model_id"),
    }


def export_batch(project: Project, batch_id: str) -> dict:
    led = Ledger(project)
    batch = led.require_approved_batch(batch_id)
    cfg = project.config()
    from .jsonio import read_json

    bible = read_json(project.bible_dir / "bible.json")
    sb = project.storyboard()
    by_id = {s["id"]: s for s in sb["scenes"]}
    jobs = [j for j in (scene_job(by_id[i], cfg, bible) for i in batch["scenes"]) if j]
    spec = {
        "batch": batch_id,
        "kind": batch["kind"],
        "approved_max_credits": batch.get("approved_max_credits"),
        "flow_id": cfg.get("elevencreative", {}).get("flow_id"),
        "rules": [
            "Run creative_run_flow_nodes(estimate_only=true) on all job nodes first; stop if the sum exceeds approved_max_credits.",
            "One call per node; never call a generation twice to retry - record the failure and ask.",
            "generations_count = 1 for video nodes.",
            "Seedance: keep generate_audio=true when reference_audios is wired (audio is stripped later).",
        ],
        "jobs": jobs,
    }
    out = project.jobs_dir / f"{batch_id}.json"
    write_json(out, spec)
    return {"file": str(out), **spec}
