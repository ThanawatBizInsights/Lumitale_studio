# Production workflow and approval gates

`lt` below means `python -m studio.cli` (or `lumitale` after `pip install -e .`). `<p>` is the project name.

| Step | Command / action | Gate |
|---|---|---|
| 0 | Audit tools, models, prices ([TOOL_AUDIT.md](TOOL_AUDIT.md)) | — |
| 1 | `lt new <p>` → `lt import-audio <p> song.wav --lyrics song.lrc` | |
| 2 | `lt analyse <p>` (options: `--start-bpm`, `--downbeat-offset`, `--sections`, `--vocal-stem`, `--dynamic-grid`) | |
| 3 | Fill `bible/bible.json` story arc → `lt storyboard <p>` → edit → `lt prompts <p>` | |
| 4 | `lt timeline <p>` + Remotion Studio = **free animatic** (storyboard cards on the real master, beat ticks) | **Gate 1** |
| 5 | Character and environment references (Seedream batch `--kind references`, or supplied art) | **Gate 2** |
| 6 | `lt segments <p>`, upload refs and segments, `lt asset …`, `lt experiment <p>`, `lt cost <p> --experiment` + real `estimate_only` | **Gate 3** |
| 7 | Run the experiment batch → `lt take …` → `lt render <p> --frames a-b` | **Gate 4** |
| 8 | Production batches (scene groups) → takes → `lt review` per scene | **Gate 5** |
| 9 | `lt render <p>` (draft overlay, unapproved takes allowed) | **Gate 6** |
| 10 | `lt render <p> --final` (+ `--comp Reel` when requested) | **Gate 7** |

Record each gate decision with `lt gate <p> <n> approved|rejected --notes "…"`. `lt status <p>` shows gates,
batches, spend, retries and scene states.

## Gate checklists

**Gate 1 — audio analysis and storyboard.** Tempo and bar 1 sound right (watch the beat dot in the animatic).
Section names are correct (rename `sections[].name` / `label` in `analysis.json` and rebuild). Lyric timing is
right (`timing_source` is `lrc`, `scribe` or a reviewed `estimated`). Every scene has an action; there are no
`TODO`s. The strategy mix is acceptable.

**Gate 2 — characters and visual direction.** For each character: front, ¾ and performance stills; a 3–6 word
`identity_cue`; wardrobe. Environment plates and a style block (look, palette, lens, lighting, negatives).
Approved files live in `bible/refs/` and are registered as assets.

**Gate 3 — cost estimate.** `lt cost` (planning) plus the real `estimate_only` sum for the batch nodes, recorded with
`lt batch <p> estimate --id Bxx --credits N`. Check it against `account_get_usage`, then approve with
`lt batch <p> approve --id Bxx --max-credits N`.

**Gate 4 — experimental 15-second video.** Identity holds across shots, lip-sync is believable, cuts land on the
beat, transitions feel musical, and the per-second cost matches the estimate. Decide the model and resolution
for production here.

**Gate 5 — individual scenes.** Approve or reject every take. Rejected scenes can only be regenerated in a new
approved batch.

**Gate 6 — complete draft.** A full render with the DRAFT overlay: pacing, story, continuity, lyrics.

**Gate 7 — final HD export.** Every scene approved, no overlay, master hash verified, 1920×1080 H.264 with the master
muxed in. The Reel is rendered only when requested.

## Run a batch (agent procedure via the ElevenLabs MCP)

Preconditions: the batch is approved (`lt batch <p> jobs --id Bxx` succeeds) and `missing_uploads` is empty.

1. Read `jobs/Bxx.json` and the project `flow_id` (create the flow once with `creative_create_flow` and store
   `flow_id`/`flow_url` in `project.json → elevencreative`).
2. For each input asset: `creative_add_flow_asset_node(content_asset_id=…)`. Reuse a node if it is already on the flow.
3. For each job: `creative_add_flow_node(node_type, model_id, model_parameters, prompt, label=job.label,
   connect_from=[…])`, then `creative_connect_flow_nodes` with `target_port` set to each input's `port`.
   Call `creative_get_model_schema` first if a parameter has changed.
4. `creative_run_flow_nodes(estimate_only=true)` for **all** job nodes. If the sum exceeds `approved_max_credits`,
   stop and report back (re-estimate: `lt batch estimate`, a new approval is needed).
5. `creative_run_flow_nodes(node_ids=[…])` **once** (video nodes produce one take). Poll
   `creative_get_flow_run_status` every `poll_after_seconds` until `all_completed` or `has_failures`.
6. For each result: download it, then `lt take <p> <scene> <file> --batch Bxx --generation-id … --credits …
   --flow-id … --node-id …`. For a failure: `lt fail …`. **Never call a generation twice to retry.**
7. Report the takes for review (Gate 5).

## Regenerating one scene
```bash
lt review <p> S014 reject --notes "identity drift at 2s"
# edit storyboard.json scene S014 (shot.action / prompt) or the bible, then
lt prompts <p> --scene S014
lt batch <p> create --kind production --scenes S014
lt cost <p>            # Gate 3 for this mini-batch
lt batch <p> approve --id B07
lt batch <p> jobs --id B07
```
Approved scenes are refused unless you pass `--force --reason "…"`, and the reason is logged.

## Singing scenes
- Default path: **Aurora 2**. Input the character's `performance_still` and the scene's vocal segment
  (`segments/Sxxx.wav`; a vocal stem is better: run the voice-isolator node, or export stems from the DAW).
- Alternative: generate the shot with Seedance using the audio reference, then fix the mouth with **Sync 3**
  (`sync_mode=cut_off`) on the approved clip. This keeps the camera move and costs a lipsync pass, not a regeneration.
- Aurora output length = audio length, so cut the segment to the exact scene window. The generated window
  includes `handle_s` if configured.

## Remotion
```bash
cd remotion && npm i
npx remotion studio            # choose project via props: {"projectId":"<p>"}
```
`lt render` drives `npx remotion render` with `--muted`, then muxes the master. If Remotion cannot download a
browser, set `REMOTION_BROWSER_EXECUTABLE` to a headless Chrome.
