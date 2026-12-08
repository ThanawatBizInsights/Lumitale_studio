# Architecture

```
            ┌───────────────────────── project folder (source of truth) ─────────────────────────┐
 master.wav │ audio/master (read-only, sha256)   lyrics/   bible/bible.json + refs/               │
 lyrics ───▶│ storyboard/analysis.json ─▶ storyboard/storyboard.json ─▶ segments/Sxxx.wav        │
            │ ledger/gates.json · batches.json · generations.jsonl     jobs/Bxx.json              │
            │ clips/raw (as downloaded) ─▶ clips/clean (silent, 30 fps CFR)     renders/          │
            └────────────▲──────────────────────────────┬─────────────────────────────▲──────────┘
                         │ take/fail/review              │ job specs (approved batch)  │ timeline.json
                         │                               ▼                             │
              ┌──────────┴───────────┐      ┌──────────────────────────┐     ┌────────┴─────────┐
              │ studio (Python CLI)  │      │ ElevenCreative            │     │ Remotion          │
              │ analysis · storyboard│      │  via MCP (agent)          │     │  YouTube 1920×1080│
              │ ffmpeg · prompts ·   │      │  or web app (manual)      │     │  Reel 1080×1920   │
              │ costs · ledger/gates │      │  Seedance / Aurora / Sync │     │  master audio only│
              └──────────────────────┘      └──────────────────────────┘     └──────────────────┘
```

## Separation of concerns

| Layer | Owns | Costs credits? |
|---|---|---|
| `studio/` (Python) | analysis, storyboard, FFmpeg segments, prompts, cost estimates, gates, ledger, clip intake, timeline export, final mux | never |
| ElevenCreative | image/video generation on one reusable flow per project | yes. Only through an **approved batch** |
| Agent (Claude via MCP) | turns `jobs/Bxx.json` into flow nodes, prices with `estimate_only`, runs once, polls, downloads, records | only what the batch approves |
| Remotion | frame-exact assembly, transitions, overlays, both aspect ratios | never |

Python cannot call MCP tools, so the boundary is a **job spec file**. It is the same file whether an agent or a
person executes it, which is how the manual fallback stays first-class.

## Key modules

| File | Purpose |
|---|---|
| `studio/audio.py` | lossless-only import, read-only copy, sha256 verification, sample-accurate FFmpeg segment cuts |
| `studio/analysis.py` | beat tracking → constant-tempo grid (LSQ + onset comb refinement), downbeat phase (harmonic change + low-end onsets), bar-synchronous checkerboard-novelty sections, energy, accents, vocal phrases |
| `studio/lyrics.py` | `.lrc` / `.txt` / Scribe JSON parsing; untimed lines aligned to vocal phrases (flagged `estimated`) |
| `studio/storyboard.py` | bar-aligned scenes per section, strategy choice (narrative/performance/still/reuse), shot grammar by energy, transitions, budget downgrade, Gate 4 window |
| `studio/prompts.py` | model-specific prompt assembly from the bible (rules taken from the model guides) |
| `studio/costs.py` | rate-card estimates, retry factor, unpriced flags |
| `studio/ledger.py` | 7 gates, spend batches, append-only generation log, scene review, **spend guard** |
| `studio/jobs.py` | exact MCP node specs for an approved batch, plus a missing-upload report |
| `studio/media.py` | take intake: raw copy and a silent 30 fps H.264 edit copy |
| `studio/timeline.py` | Remotion timeline JSON with frame-exact cuts, trims, transitions, lyrics, beats |
| `remotion/src/*` | `YouTube` and `Reel` compositions, `Shot` (video/Ken Burns/storyboard card), overlays |

## Data contracts

- `schemas/storyboard.schema.json` is validated on every save.
- **Scene** = one shot on the timeline. It has `start_s/end_s` on bar lines, `start_frame/end_frame` at the
  project fps, a `strategy`, `generation` (model, params, `gen_start_s`, `gen_duration_s`, `audio_ref`), `prompt`,
  `transition_in`, `reel` composition hints, `status`, `takes[]` and `approved_generation_id`.
- **Ledger events** (`generations.jsonl`): `gate`, `batch_created`, `batch_estimate`, `batch_approved`, `generation`
  (model, params, flow/node/generation ids, credits, attempt, retry flag, file), `review`, `render`.

## Audio integrity

1. The master is imported once, hashed and made read-only.
2. Segments are new files cut from it, used only as model references.
3. Generated clips are always muted in Remotion, and the `clips/clean` copies have no audio stream at all.
4. `lumitale render` re-verifies the hash. It renders picture only, then muxes the **original master** with
   FFmpeg (AAC 320k / 48 kHz for delivery). A test confirms the rendered audio correlates 0.9999 with the master
   at zero lag.

## Sync model

- Every cut is a bar line (frame = round(t × fps)), and the scene list is gapless.
- `trimBeforeFrames = (scene.start − gen_start) × fps` aligns a generated clip with the music it was choreographed to.
- Cross-fades pull the incoming clip earlier by N frames instead of moving the cut. Flashes and whips sit on the
  section downbeat.
- Reuse scenes reference another scene's approved take (plus an offset), so a repeated chorus stays lip-synced
  when the lyrics are identical.

## Reel (1080×1920) composition

The Reel is composed separately, not centre-cropped from 16:9 (a 720p source cropped to 9:16 would be
upscaled about 4.7×). Per scene, `reel.mode` chooses:
- `crop`: full-bleed crop around `focus_x/focus_y` (performance close-ups);
- `letterbox`: the full 16:9 frame over a blurred full-bleed backdrop, with room for lyric captions;
- `vertical_generation`: a separately generated 9:16 clip for hero shots (costs credits, so it needs its own batch).
