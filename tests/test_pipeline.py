"""End-to-end pipeline test on a synthetic song (no network, no credits)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))


@pytest.fixture(scope="module")
def proj(tmp_path_factory, monkeypatch_module):
    tmp = tmp_path_factory.mktemp("lt")
    subprocess.run([sys.executable, str(REPO / "scripts/make_test_song.py"), str(tmp / "song")], check=True)
    monkeypatch_module.setenv("LUMITALE_PROJECTS_DIR", str(tmp / "projects"))
    import importlib

    import studio.config
    importlib.reload(studio.config)
    import studio.project
    importlib.reload(studio.project)
    from studio import cli
    importlib.reload(cli)
    cli.main(["new", "demo"])
    cli.main(["import-audio", "demo", str(tmp / "song/test_song.wav"), "--lyrics", str(tmp / "song/test_song.lrc")])
    cli.main(["analyse", "demo"])
    cli.main(["storyboard", "demo"])
    cli.main(["segments", "demo"])
    return studio.project.Project.open("demo"), tmp, cli


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


def test_analysis_matches_known_structure(proj):
    p, _, _ = proj
    a = json.loads(p.analysis_path.read_text())
    assert abs(a["tempo_bpm"] - 120) < 0.5
    assert len(a["beats"]) in range(158, 162)
    assert abs(a["bars"][0]) < 0.1 and abs(a["bars"][1] - 2.0) < 0.05
    starts = [round(s["start_s"]) for s in a["sections"]]
    assert starts == [0, 8, 24, 40, 56, 72]
    assert [s["label"] for s in a["sections"]] == ["intro", "verse", "chorus", "verse", "chorus", "outro"]


def test_storyboard_is_bar_aligned_and_valid(proj):
    p, _, _ = proj
    sb = p.storyboard()
    bars = json.loads(p.analysis_path.read_text())["bars"]
    for s in sb["scenes"]:
        assert min(abs(s["start_s"] - b) for b in bars + [0.0]) < 1e-3
    assert any(s["strategy"] == "reuse" for s in sb["scenes"]), "repeated chorus should reuse footage"
    for s in sb["scenes"]:
        g = s["generation"]
        if g.get("model_id") == "bytedance-seedance-v2.5":
            assert 4 <= g["model_parameters"]["duration_secs"] <= 30
            assert g["model_parameters"]["generate_audio"] is True  # required with reference_audios


def test_segments_cover_generation_windows(proj):
    from studio.audio import audio_info

    p, _, _ = proj
    for s in p.storyboard()["scenes"]:
        g = s["generation"]
        if g.get("needs_audio_ref"):
            info = audio_info(p.root / g["audio_ref"])
            assert abs(info["duration_s"] - g["gen_duration_s"]) < 0.05


def test_spend_guard_and_no_regeneration(proj):
    from studio.ledger import Ledger, SpendBlocked

    p, tmp, cli = proj
    led = Ledger(p)
    b = led.create_batch("experiment", ["S005", "S006"], 30000)
    with pytest.raises(SpendBlocked):
        led.approve_batch(b["id"])          # gates 1-3 not approved
    with pytest.raises(SpendBlocked):
        led.require_approved_batch(b["id"])  # jobs cannot be exported
    for g in (1, 2, 3):
        led.set_gate(g, "approved")
    led.approve_batch(b["id"])
    cli.main(["batch", "demo", "jobs", "--id", b["id"]])
    spec = json.loads((p.jobs_dir / f"{b['id']}.json").read_text())
    assert {j["scene_id"] for j in spec["jobs"]} == {"S005", "S006"}
    with pytest.raises(SpendBlocked):
        led.create_batch("production", ["S005"], 1)  # gate 4 needed for production approval below
        led.approve_batch("B02")

    # a fake generated clip WITH an audio track
    clip = tmp / "gen.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=24",
                    "-f", "lavfi", "-i", "sine=frequency=440", "-t", "4", "-shortest", "-c:v", "libx264",
                    "-c:a", "aac", str(clip)], check=True)
    cli.main(["take", "demo", "S005", str(clip), "--batch", b["id"], "--generation-id", "gen_test_1",
              "--credits", "11203"])
    from studio.media import probe_video

    clean = p.clips_clean / "S005_t1.mp4"
    info = probe_video(clean)
    assert not info["has_audio"] and abs(info["fps"] - 30) < 0.01
    led.review_scene("S005", "approve", generation_id="gen_test_1")
    with pytest.raises(SpendBlocked):
        led.create_batch("production", ["S005"], 11203)  # approved clip is protected
    forced = led.create_batch("production", ["S005"], 11203, force=True, reason="director wants new angle")
    assert forced["forced_regeneration"] == ["S005"]
    assert led.summary()["credits_spent"] == 11203


def test_timeline_export_and_master_untouched(proj, tmp_path):
    from studio import audio, timeline

    p, _, _ = proj
    out = timeline.export(p, public_dir=tmp_path)
    tl = json.loads(out.read_text())
    assert tl["durationInFrames"] == 2400
    s5 = next(c for c in tl["clips"] if c["id"] == "S005")
    assert s5["kind"] == "video" and s5["approved"] and (tmp_path / s5["src"]).exists()
    assert all(c["kind"] == "placeholder" for c in tl["clips"] if c["id"] in ("S010", "S011"))
    frames = [(c["from"], c["from"] + c["durationInFrames"]) for c in tl["clips"]]
    assert frames[0][0] == 0 and all(a[1] == b[0] for a, b in zip(frames, frames[1:]))  # gapless
    assert audio.verify_master(p)
