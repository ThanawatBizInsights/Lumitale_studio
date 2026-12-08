"""Credit estimates from the verified rate card (config/models.json).

These are *planning* numbers. Gate 3 requires the real price: the agent runs
``creative_run_flow_nodes(estimate_only=true)`` on the actual nodes and the
result is recorded with ``lumitale ledger estimate``. Unpriced models
(Aurora, Sync 3 need wired inputs before they can be priced) use a
conservative placeholder rate and are flagged.
"""
from __future__ import annotations

from .config import model

PLACEHOLDER_RATE = 2800.0  # credits/s, = Seedance 2.5 720p; deliberately conservative


def scene_cost(scene: dict) -> dict:
    gen = scene.get("generation") or {}
    mid = gen.get("model_id")
    if scene["status"] == "approved" or scene["strategy"] == "reuse" or not mid:
        return {"credits": 0.0, "priced": True, "basis": "approved/reuse"}
    m = model(mid)
    if "credits_per_image" in m:
        return {"credits": m["credits_per_image"], "priced": True, "basis": f"{mid} x1 image"}
    secs = float(gen.get("gen_duration_s") or 0)
    res = (gen.get("model_parameters") or {}).get("resolution", "720p")
    rates = m.get("credits_per_second") or {}
    if res in rates:
        return {"credits": rates[res] * secs, "priced": True, "basis": f"{mid} {res} {secs:.1f}s"}
    return {"credits": PLACEHOLDER_RATE * secs, "priced": False,
            "basis": f"{mid} {res} {secs:.1f}s @ placeholder {PLACEHOLDER_RATE}/s"}


def storyboard_cost(sb: dict, *, retry_factor: float = 1.3, reference_images: int = 0) -> dict:
    rows, total, unpriced = [], 0.0, 0
    by_strategy: dict[str, dict] = {}
    for s in sb["scenes"]:
        c = scene_cost(s)
        rows.append({"scene": s["id"], "strategy": s["strategy"], **c})
        total += c["credits"]
        unpriced += 0 if c["priced"] else 1
        agg = by_strategy.setdefault(s["strategy"], {"scenes": 0, "seconds": 0.0, "credits": 0.0})
        agg["scenes"] += 1
        agg["seconds"] += s["duration_s"]
        agg["credits"] += c["credits"]
    still_rate = model("bytedance-seedream-5.5")["credits_per_image"]
    refs = reference_images * still_rate
    return {
        "rows": rows,
        "by_strategy": {k: {**v, "credits": round(v["credits"]), "seconds": round(v["seconds"], 1)}
                        for k, v in by_strategy.items()},
        "reference_image_credits": round(refs),
        "total_credits": round(total + refs),
        "with_retries_credits": round((total + refs) * retry_factor),
        "retry_factor": retry_factor,
        "unpriced_scenes": unpriced,
    }


def format_report(est: dict, remaining: float | None = None) -> str:
    lines = ["strategy      scenes  seconds     credits"]
    for k, v in sorted(est["by_strategy"].items()):
        lines.append(f"{k:<12} {v['scenes']:>6} {v['seconds']:>8.1f} {v['credits']:>11,}")
    lines.append(f"reference images              {est['reference_image_credits']:>11,}")
    lines.append(f"TOTAL (first takes)           {est['total_credits']:>11,}")
    lines.append(f"TOTAL with x{est['retry_factor']} retries      {est['with_retries_credits']:>11,}")
    if est["unpriced_scenes"]:
        lines.append(f"! {est['unpriced_scenes']} scene(s) use a placeholder rate - price them with estimate_only")
    if remaining is not None:
        lines.append(f"credits remaining on account  {remaining:>11,.0f}")
        if est["with_retries_credits"] > remaining:
            lines.append("! plan exceeds remaining credits")
    return "\n".join(lines)
