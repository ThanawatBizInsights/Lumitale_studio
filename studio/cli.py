"""`lumitale` command line. Run `python -m studio.cli --help`."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import analysis as analysis_mod
from . import audio, costs, jobs, ledger, lyrics, media, storyboard, timeline
from .jsonio import read_json, write_json
from .project import Project


def _p(args) -> Project:
    return Project.open(args.project)


def _print(obj) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False) if not isinstance(obj, str) else obj)


# ---------------------------------------------------------------- commands
def cmd_new(a):
    p = Project.create(a.name, a.title)
    _print(f"Created {p.root}")


def cmd_import(a):
    p = _p(a)
    song = audio.import_master(p, Path(a.wav), Path(a.lyrics) if a.lyrics else None)
    _print(song)


def cmd_verify(a):
    p = _p(a)
    ok = audio.verify_master(p)
    _print("master OK (sha256 matches import)" if ok else "MASTER CHANGED - sha256 mismatch!")
    sys.exit(0 if ok else 1)


def cmd_analyse(a):
    p = _p(a)
    res = analysis_mod.analyse(p.master_path(), beats_per_bar=a.beats_per_bar, downbeat_offset=a.downbeat_offset,
                               n_sections=a.sections, start_bpm=a.start_bpm,
                               vocal_stem=Path(a.vocal_stem) if a.vocal_stem else None,
                               fixed_grid=not a.dynamic_grid)
    cfg = p.config()
    lyr_path = cfg.get("song", {}).get("lyrics")
    if lyr_path:
        lines = lyrics.parse(p.root / lyr_path)
        if all(l.get("start_s") is not None for l in lines):
            lines = lyrics.close_open_lines(lines, res["vocal_phrases"], res["duration_s"])
        else:
            lines = lyrics.align_to_phrases(lines, res["vocal_phrases"])
        res["lyrics"] = lines
    else:
        res["lyrics"] = []
    write_json(p.analysis_path, res)
    _print({k: res[k] for k in ("duration_s", "tempo_bpm", "seconds_per_bar")}
           | {"beats": len(res["beats"]), "bars": len(res["bars"]), "vocal_phrases": len(res["vocal_phrases"]),
              "lyric_lines": len(res["lyrics"]),
              "sections": [f"{s['name']} {s['start_s']:.2f}-{s['end_s']:.2f} (E={s['energy_norm']:.2f})"
                           for s in res["sections"]]})


def cmd_storyboard(a):
    p = _p(a)
    res = read_json(p.analysis_path)
    bible = read_json(p.bible_dir / "bible.json")
    if p.storyboard_path.exists() and not a.overwrite:
        sys.exit("storyboard.json exists; pass --overwrite to rebuild it (approved scenes would be lost).")
    sb = storyboard.build(res, res.get("lyrics", []), bible, p.config())
    if a.budget:
        changed = storyboard.apply_budget(sb, a.budget, costs.storyboard_cost)
        if changed:
            from . import prompts
            for sc in sb["scenes"]:
                if sc["id"] in changed:
                    sc["prompt"], sc["negative_prompt"] = prompts.compose(sc, bible, res)
            print(f"Budget: downgraded {len(changed)} scene(s) to stills: {', '.join(changed)}")
    p.save_storyboard(sb)
    _print(f"{len(sb['scenes'])} scenes -> {p.storyboard_path}")
    _print(costs.format_report(costs.storyboard_cost(sb, reference_images=a.ref_images)))


def cmd_segments(a):
    p = _p(a)
    written = audio.cut_scene_segments(p, handle_s=0.0, fade_ms=a.fade_ms)
    _print(f"{len(written)} audio reference segments in {p.segments_dir}")


def cmd_prompts(a):
    p = _p(a)
    from . import prompts

    sb, res = p.storyboard(), read_json(p.analysis_path)
    bible = read_json(p.bible_dir / "bible.json")
    for s in sb["scenes"]:
        if a.scene and s["id"] not in a.scene:
            continue
        if s["status"] == "approved" and not a.include_approved:
            continue
        s["prompt"], s["negative_prompt"] = prompts.compose(s, bible, res)
    p.save_storyboard(sb)
    _print("prompts refreshed")


def cmd_cost(a):
    p = _p(a)
    sb = p.storyboard()
    if a.experiment:
        sb = storyboard.experiment_window(sb, a.start, a.length)
    est = costs.storyboard_cost(sb, retry_factor=a.retry_factor, reference_images=a.ref_images)
    _print(costs.format_report(est, a.remaining))
    if a.json:
        _print(est)


def cmd_experiment(a):
    p = _p(a)
    exp = storyboard.experiment_window(p.storyboard(), a.start, a.length)
    out = p.storyboard_dir / "experiment.json"
    write_json(out, exp)
    _print({"window": exp["experiment"], "scenes": [f"{s['id']} {s['strategy']} {s['start_s']}-{s['end_s']}"
                                                     for s in exp["scenes"]], "file": str(out)})
    _print(costs.format_report(costs.storyboard_cost(exp)))


def cmd_gate(a):
    led = ledger.Ledger(_p(a))
    if a.status:
        _print(led.set_gate(a.n, a.status, a.by, a.notes or ""))
    else:
        _print(led.gates())


def cmd_batch(a):
    p = _p(a)
    led = ledger.Ledger(p)
    if a.action == "create":
        sb = p.storyboard()
        ids = a.scenes or [s["id"] for s in sb["scenes"] if s["status"] in ("planned", "rejected")]
        sub = {**sb, "scenes": [s for s in sb["scenes"] if s["id"] in ids]}
        est = costs.storyboard_cost(sub)["total_credits"]
        _print(led.create_batch(a.kind, ids, est, force=a.force, reason=a.reason or ""))
    elif a.action == "estimate":
        _print(led.set_batch_estimate(a.id, a.credits))
    elif a.action == "approve":
        _print(led.approve_batch(a.id, a.by, a.max_credits))
    elif a.action == "jobs":
        spec = jobs.export_batch(p, a.id)
        _print({"file": spec["file"], "jobs": len(spec["jobs"]),
                "missing_uploads": sorted({m for j in spec["jobs"] for m in j["missing_uploads"]})})
    else:
        _print(led.batches())


def cmd_asset(a):
    p = _p(a)
    cfg = p.config()
    cfg.setdefault("assets", {})[a.path] = {"asset_id": a.asset_id, "node_id": a.node_id, "at": ledger.now()}
    p.save_config(cfg)
    _print(cfg["assets"][a.path])


def cmd_take(a):
    p = _p(a)
    info = media.add_take(p, a.scene, Path(a.file), fps=p.storyboard()["fps"])
    led = ledger.Ledger(p)
    sc = next(s for s in p.storyboard()["scenes"] if s["id"] == a.scene)
    led.record_generation(a.scene, a.batch, model_id=(sc.get("generation") or {}).get("model_id") or "",
                          status="succeeded", flow_id=a.flow_id or "", node_id=a.node_id or "",
                          generation_id=a.generation_id, credits=a.credits, file=info["raw"],
                          params=(sc.get("generation") or {}).get("model_parameters"), notes=a.notes or "")
    _print(info)


def cmd_fail(a):
    led = ledger.Ledger(_p(a))
    _print(led.record_generation(a.scene, a.batch, model_id=a.model_id, status="failed",
                                 generation_id=a.generation_id or "", credits=a.credits, notes=a.notes or ""))


def cmd_review(a):
    _print(ledger.Ledger(_p(a)).review_scene(a.scene, a.decision, generation_id=a.generation_id,
                                             by=a.by, notes=a.notes or ""))


def cmd_status(a):
    _print(ledger.Ledger(_p(a)).summary())


def cmd_timeline(a):
    out = timeline.export(_p(a), use_unapproved=not a.approved_only)
    _print(f"timeline -> {out}")


def cmd_render(a):
    """Render through Remotion, then lay the untouched master over the picture."""
    import os
    import subprocess

    from .config import REMOTION_DIR

    p = _p(a)
    if not audio.verify_master(p):
        sys.exit("Master hash mismatch - refusing to render.")
    if a.final:
        led = ledger.Ledger(p)
        if not led.gate_ok(6):
            sys.exit("BLOCKED: final render needs Gate 6 (complete draft) approved.")
        missing = [s["id"] for s in p.storyboard()["scenes"] if s["status"] != "approved"]
        if missing:
            sys.exit(f"BLOCKED: final render needs every scene approved; not approved: {missing}")
    timeline.export(p, use_unapproved=not a.final)
    p.renders_dir.mkdir(parents=True, exist_ok=True)
    tag = "final" if a.final else "draft"
    picture = p.renders_dir / f"{p.id}_{a.comp}_{tag}_picture.mp4"
    props = json.dumps({"projectId": p.id, "draft": not a.final, "showLyrics": a.lyrics or a.comp == "Reel",
                        "timeline": None})
    cmd = ["npx", "remotion", "render", a.comp, str(picture), f"--props={props}", "--muted",
           "--codec=h264", f"--crf={a.crf}", "--log=error"]
    be = os.environ.get("REMOTION_BROWSER_EXECUTABLE")
    if be:
        cmd.append(f"--browser-executable={be}")
    if a.frames:
        cmd.append(f"--frames={a.frames}")
    subprocess.run(cmd, cwd=REMOTION_DIR, check=True)
    out = p.renders_dir / f"{p.id}_{a.comp}_{tag}.mp4"
    master = p.master_path()
    start = 0.0
    if a.frames:
        start = int(a.frames.split("-")[0]) / p.storyboard()["fps"]
    audio.run_ffmpeg(["-i", str(picture), "-ss", f"{start:.6f}", "-i", str(master), "-map", "0:v:0", "-map", "1:a:0",
                      "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-shortest",
                      "-movflags", "+faststart", str(out)])
    picture.unlink()
    ledger.Ledger(p).log("render", comp=a.comp, final=a.final, file=str(out.relative_to(p.root)))
    _print(f"rendered -> {out}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="lumitale", description="LumiTale Music Video Studio")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def P(name, fn, help_):
        sp = sub.add_parser(name, help=help_)
        if name != "new":
            sp.add_argument("project", help="project name (under projects/) or path")
        sp.set_defaults(fn=fn)
        return sp

    sp = P("new", cmd_new, "create a project from the template")
    sp.add_argument("name"); sp.add_argument("--title")

    sp = P("import-audio", cmd_import, "import the master WAV (+ lyrics) read-only")
    sp.add_argument("wav"); sp.add_argument("--lyrics")

    P("verify", cmd_verify, "check the master is byte-identical to the import")

    sp = P("analyse", cmd_analyse, "tempo, beats, bars, sections, vocal phrases, lyric timing")
    sp.add_argument("--beats-per-bar", type=int, default=4)
    sp.add_argument("--downbeat-offset", type=int)
    sp.add_argument("--sections", type=int, help="force number of sections")
    sp.add_argument("--start-bpm", type=float, help="tempo hint (e.g. if detected at double/half time)")
    sp.add_argument("--vocal-stem", help="isolated vocal WAV for better phrase detection")
    sp.add_argument("--dynamic-grid", action="store_true", help="keep raw tracked beats (rubato / tempo changes)")

    sp = P("storyboard", cmd_storyboard, "build storyboard.json from analysis + bible")
    sp.add_argument("--overwrite", action="store_true")
    sp.add_argument("--budget", type=float, help="downgrade narrative scenes to stills to fit this many credits")
    sp.add_argument("--ref-images", type=int, default=12, help="reference stills to budget for")

    sp = P("segments", cmd_segments, "cut per-scene audio reference WAVs with FFmpeg")
    sp.add_argument("--fade-ms", type=int, default=10)

    sp = P("prompts", cmd_prompts, "re-compose prompts after editing the bible/storyboard")
    sp.add_argument("--scene", nargs="*"); sp.add_argument("--include-approved", action="store_true")

    sp = P("cost", cmd_cost, "estimate credits from the rate card")
    sp.add_argument("--experiment", action="store_true")
    sp.add_argument("--start", type=float); sp.add_argument("--length", type=float, default=15.0)
    sp.add_argument("--retry-factor", type=float, default=1.3)
    sp.add_argument("--ref-images", type=int, default=0)
    sp.add_argument("--remaining", type=float, help="credits left on the account")
    sp.add_argument("--json", action="store_true")

    sp = P("experiment", cmd_experiment, "make the Gate 4 15-second test storyboard")
    sp.add_argument("--start", type=float); sp.add_argument("--length", type=float, default=15.0)

    sp = P("gate", cmd_gate, "show or set approval gates 1-7")
    sp.add_argument("n", type=int, nargs="?"); sp.add_argument("status", nargs="?",
                                                               choices=["approved", "rejected", "pending"])
    sp.add_argument("--by", default="director"); sp.add_argument("--notes")

    sp = P("batch", cmd_batch, "spend batches: list|create|estimate|approve|jobs")
    sp.add_argument("action", choices=["list", "create", "estimate", "approve", "jobs"])
    sp.add_argument("--id"); sp.add_argument("--kind", default="production",
                                             choices=["references", "experiment", "production"])
    sp.add_argument("--scenes", nargs="*"); sp.add_argument("--credits", type=float)
    sp.add_argument("--max-credits", type=float); sp.add_argument("--by", default="director")
    sp.add_argument("--force", action="store_true"); sp.add_argument("--reason")

    sp = P("asset", cmd_asset, "register an uploaded ElevenCreative asset id for a local file")
    sp.add_argument("path", help="path relative to the project"); sp.add_argument("asset_id")
    sp.add_argument("--node-id")

    sp = P("take", cmd_take, "add a downloaded generation (strips audio) and log it")
    sp.add_argument("scene"); sp.add_argument("file"); sp.add_argument("--batch", required=True)
    sp.add_argument("--generation-id", required=True); sp.add_argument("--credits", type=float)
    sp.add_argument("--flow-id"); sp.add_argument("--node-id"); sp.add_argument("--notes")

    sp = P("fail", cmd_fail, "log a failed generation")
    sp.add_argument("scene"); sp.add_argument("--batch", required=True); sp.add_argument("--model-id", required=True)
    sp.add_argument("--generation-id"); sp.add_argument("--credits", type=float); sp.add_argument("--notes")

    sp = P("review", cmd_review, "approve or reject a scene take")
    sp.add_argument("scene"); sp.add_argument("decision", choices=["approve", "reject"])
    sp.add_argument("--generation-id"); sp.add_argument("--by", default="director"); sp.add_argument("--notes")

    P("status", cmd_status, "gates, batches, spend, retries, scene states")

    sp = P("timeline", cmd_timeline, "export the Remotion timeline + media")
    sp.add_argument("--approved-only", action="store_true")

    sp = P("render", cmd_render, "render draft/final via Remotion and mux the untouched master")
    sp.add_argument("--comp", default="YouTube", choices=["YouTube", "Reel"])
    sp.add_argument("--final", action="store_true", help="Gate 7 render: approved scenes only, no overlay")
    sp.add_argument("--lyrics", action="store_true", help="burn lyric captions into the YouTube cut")
    sp.add_argument("--frames", help="e.g. 600-1049 for a partial render (Gate 4 test)")
    sp.add_argument("--crf", type=int, default=16)

    a = ap.parse_args(argv)
    try:
        a.fn(a)
    except ledger.SpendBlocked as exc:
        sys.exit(f"BLOCKED: {exc}")


if __name__ == "__main__":
    main()
