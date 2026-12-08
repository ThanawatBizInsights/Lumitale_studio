# LumiTale Music Video Studio

A reusable system for turning an existing song into a cinematic music video. It uses **ElevenCreative**
(Seedance 2.5 for narrative shots, Creatify Aurora 2 / Sync 3 for singing) for generation, **FFmpeg + Python**
for analysis and audio, and **Remotion** for frame-exact assembly. Seven approval gates sit between you and any
credit spend.

> Status: **architecture and tooling ready; no paid generation run.** Next step: Gate 1 for your song
> (see [docs/PRODUCTION_PLAN.md](docs/PRODUCTION_PLAN.md)).

## Principles
- **The song is never altered.** The master is imported read-only and sha256-verified before every render. All
  generated clip audio is stripped, and the final file carries the original master.
- **Every cut lands on the music.** Scenes sit on bar lines from a fitted beat grid. Transitions hit section downbeats.
- **No spend without approval.** Paid jobs exist only inside approved batches, which need the right gates. Approved
  clips are protected from regeneration.
- **Everything is structured JSON** and the ledger is append-only: model, params, flow/node/generation ids,
  credits, retries, approvals.
- **Works with or without MCP.** Job specs run through the ElevenLabs MCP (agent) or by hand in the web app.

## Quick start
```bash
pip install -r requirements.txt            # or: pip install -e .
(cd remotion && npm i)
cp .env.example .env                       # credentials only via environment variables

python -m studio.cli new my-song --title "My Song"
python -m studio.cli import-audio my-song /path/master.wav --lyrics /path/lyrics.lrc
python -m studio.cli analyse my-song
#   edit projects/my-song/bible/bible.json (characters, environments, story arc)
python -m studio.cli storyboard my-song
python -m studio.cli segments my-song
python -m studio.cli timeline my-song      # free animatic in Remotion Studio (Gate 1)
python -m studio.cli experiment my-song && python -m studio.cli cost my-song --experiment
python -m studio.cli status my-song
```
Try it without a song: `python scripts/make_test_song.py /tmp/song` creates a known-structure 80 s track
with LRC lyrics. `pytest` runs the full pipeline on it: analysis accuracy, spend guard, audio stripping,
timeline, master integrity.

## Commands
| Command | What it does |
|---|---|
| `new`, `import-audio`, `verify` | project, read-only master import, integrity check |
| `analyse` | tempo, beat grid, bars, sections, energy, accents, vocal phrases, lyric timing |
| `storyboard [--budget N]` | bar-aligned scenes with strategy, shot, prompt, transition, reel hints |
| `segments` | per-scene FFmpeg audio references |
| `prompts [--scene …]` | re-compose prompts after bible/storyboard edits |
| `cost [--experiment]`, `experiment` | planning estimates; Gate 4 15 s window |
| `gate`, `batch list/create/estimate/approve/jobs` | approvals and spend control; job specs |
| `asset` | register an uploaded ElevenCreative asset id for a local file |
| `take`, `fail`, `review` | intake a generation (audio stripped), log failures, approve/reject |
| `timeline`, `render [--final] [--comp Reel]` | Remotion export; render + master mux |

## Layout
```
config/models.json        verified model schemas + measured credit rates
schemas/                  storyboard JSON schema
studio/                   Python package (CLI: studio/cli.py)
remotion/                 YouTube (1920×1080) and Reel (1080×1920) compositions
projects/_template/       project skeleton: project.json, bible/, lyrics/, ledger/ …
scripts/make_test_song.py synthetic test song
docs/                     architecture, workflow & gates, tool audit, cost model, manual fallback, plan
```

## Documentation
- [docs/PRODUCTION_PLAN.md](docs/PRODUCTION_PLAN.md): what happens next and what's needed from you
- [docs/WORKFLOW.md](docs/WORKFLOW.md): step-by-step, gate checklists, agent batch procedure, scene regeneration
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): components, data contracts, sync and audio-integrity model
- [docs/TOOL_AUDIT.md](docs/TOOL_AUDIT.md): MCP tools, model schemas, measured prices (2026-12-08)
- [docs/COST_MODEL.md](docs/COST_MODEL.md): credit strategy and what a full video costs
- [docs/MANUAL_FALLBACK.md](docs/MANUAL_FALLBACK.md): upload/download by hand
