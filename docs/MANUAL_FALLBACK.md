# Manual upload / download fallback

Use this when MCP access is unavailable, when a tool is missing (in this session, local file upload), or when
a person prefers the web app. The project folder and ledger stay the source of truth either way.

## A. Getting local files into ElevenCreative

The session has no `creative_create_asset_upload`, so local files (audio segments, character refs) get in by one of three routes:

1. **Web upload (always works).** Open the pipeline flow (`project.json → elevencreative.flow_url`) or
   *Assets* in ElevenCreative and drag in the files from `segments/` and `bible/refs/`. Keep the file names: they
   identify the scene (e.g. `S006.wav`).
   Then either
   - let the agent find them: `creative_get_available_assets(search="S006")` → asset id, or
   - copy the asset id from the web app.

   Register each one:
   ```bash
   python -m studio.cli asset my-song segments/S006.wav <asset_id>
   ```
2. **Direct https URL.** If a file is reachable at a direct link (for example a presigned object-storage URL),
   the agent calls `creative_attach_reference_file(url=…, flow_id=…)` and registers the returned asset id. A
   Google Drive *share page* or a private GitHub URL is **not** a direct file URL.
3. **Assets already in the library** need no upload: `creative_get_available_assets` → `creative_add_flow_asset_node`.

`lumitale batch <p> jobs --id Bxx` lists every input that still lacks an asset id (`missing_uploads`).

## B. Running a job by hand

For each job in `jobs/Bxx.json`:
1. In the flow, add a *Video Generation* node with the job's `model_id` and `model_parameters`, and paste `prompt`.
2. Wire the inputs to the listed ports (`reference_images`, `reference_audios`, `image`, `audio`, …).
3. Check the credit estimate the web app shows. The batch total must stay within `approved_max_credits`.
4. Run **once**. Do not press run again to retry: a retry is a new take and goes in the ledger.

## C. Bringing results back

1. Download the take (MP4/PNG) from the node.
2. Copy its generation id from the node's history (or the URL), plus the credits charged.
3. Intake it. This keeps the raw file, writes a silent 30 fps copy and logs it:
   ```bash
   python -m studio.cli take my-song S006 ~/Downloads/S006.mp4 --batch B02 --generation-id <id> --credits <n>
   ```
   A failed run: `python -m studio.cli fail my-song S006 --batch B02 --model-id creatify-aurora-2 --notes "…"`
4. Review: `python -m studio.cli review my-song S006 approve` (or `reject --notes "…"`).

## D. Rendering without Remotion
If Node/Remotion is unavailable, `segments/` and `clips/clean/` can go straight into any NLE. Cut points come
from `storyboard.json` (`start_s`/`end_s`, or `start_frame` at 30 fps), and the audio is the untouched master in
`audio/master/`.
