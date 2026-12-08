# ElevenCreative MCP audit — 2026-12-08

Everything here was checked live through the ElevenLabs MCP connector using only read and
`estimate_only` calls. **No generation was run and no credits were spent.** Re-run the audit (see the end
of this document) before each production, because models, prices and tools change.

## Account

| Item | Value |
|---|---|
| Tier | `creator`, annual billing, credits refresh monthly |
| Credits used / limit | 10,061 / 144,577 → **≈134,500 remaining** |
| Next reset | unix 1798362135 (~2026-12-27) |
| Overage | 0 USD |
| Workspace assets library | empty (no uploaded references yet) |
| Existing flows | 8 unrelated flows (violin, phonics, Balena episodes). None reused. |

## Pipeline flow created

`LumiTale MV Studio – pipeline (audit & estimates)` — flow_id `nr8MluWTBPKli0xbio7T`
(https://elevenlabs.io/app/flows/nr8MluWTBPKli0xbio7T). It holds six **TEMPLATE … (do not run)** nodes used only for
pricing. They have never been run.

## Tools available in this session

| Need | Tool | Status |
|---|---|---|
| Discover models/ports | `creative_get_flow_node_types`, `creative_get_model_schema`, `creative_get_model_guide` | ✅ |
| Build a reusable flow | `creative_create_flow`, `creative_add_flow_node`, `creative_update_node`, `creative_connect_flow_nodes`, `creative_duplicate_flow_nodes`, `creative_expose_flow_parameter` | ✅ |
| Price before spending | `creative_run_flow_nodes(estimate_only=true)`, `creative_generate_video(estimate_only=true)` | ✅ verified |
| Run / poll | `creative_run_flow_nodes`, `creative_get_flow_run_status`, `creative_get_generations` | ✅ |
| Pin a chosen take | `creative_add_flow_asset_node(generation_id=…)` | ✅ |
| Use a library asset | `creative_get_available_assets` → `creative_add_flow_asset_node(content_asset_id=…)` | ✅ |
| Attach a file by URL | `creative_attach_reference_file(url=…)` (direct https URL only) | ✅ |
| **Upload a local file** | `creative_create_asset_upload` / `creative_finalize_asset_upload` | ❌ **Other tools mention these, but this session does not expose them.** Use the [manual fallback](MANUAL_FALLBACK.md) or a direct https URL. |
| Server-side FFmpeg | `creative_execute_sandbox` (ffmpeg, librosa…) | ✅ but **billed per second**: we do this locally for free instead |
| Transcription with word timestamps | `creative_transcribe_audio` / speech-to-text node `eleven_scribe_v1` (`include_timestamps`) | ✅ optional, for lyric alignment |
| Vocal stem | voice-isolator node `audio_isolation` | ✅ optional (paid). Gives cleaner input to Aurora |
| Music | `eleven_music_v1`, `v2`, `v2_5` | ✅ not needed: the song already exists |

## Video models used by this system (schemas verified)

### `bytedance-seedance-v2.5` — narrative and audio-driven shots
- params: `aspect_ratio` {auto, 21:9, 16:9, 4:3, 1:1, 3:4, 9:16}, `resolution` {480p, 720p, 1080p, 4k*},
  `duration_secs` 4…30 (integer), `generate_audio` bool (default true)
- input ports: `prompt`, `start_frame`, `end_frame`, `reference_images`, `reference_videos`, `reference_audios`
  (up to 10 references in total)
- guide rules we follow: the prompt is `[shot] + [subject] + [action] + [environment/lighting] + [style]`. With
  reference images, describe the **motion, not the look**, and add consistency language. Use one continuous
  action per clip. Negative phrases work. **A wired audio reference needs `generate_audio=true`**, otherwise
  the reference is ignored. The generated audio is stripped later.
- *4k is "rolling out"; fall back to 1080p if a 4k request is rejected.

### `bytedance-seedance-v2.5-flash` — cheap drafts / B-roll
Same ports. Resolution {480p, 720p}, 4…30 s.

### `creatify-aurora-2` — singing performance from one still + vocal audio
- params: `resolution` {480p, 720p, 1080p, 2K}; ports `prompt`, `image` (required), `audio` (required)
- audio ≤ 59.7 s (≤ 14.375 s at 2K). The output length equals the audio length.
- The prompt describes visual context and performance only, never the words. Use a front-facing, well-lit image
  and clean vocals.
- `creatify-aurora` (v1): 480p/720p, audio up to 5 min, exposes `guidance_scale`, `audio_guidance_scale`.

### `sync-lipsync-v3` — re-lipsync existing video
- params: `sync_mode` {cut_off, loop, bounce, silence, remap}; ports `video` (required), `audio` (required).
- Use it to turn an approved Seedance performance shot into accurate lip-sync without regenerating the shot.

### `bytedance-seedream-5.5` — references, keyframes, stills
- 16:9 at 2K by default. Supports multi-round edits that keep the rest of the image intact, which suits
  character sheets.

## Measured credit prices (`estimate_only`, 2026-12-08)

| Model | Setting | Credits | USD | Credits/s |
|---|---|---:|---:|---:|
| Seedance 2.5 | 720p, 5 s | 14,003 | 2.55 | **2,801** |
| Seedance 2.5 | 480p, 10 s | 13,022 | 2.37 | **1,302** |
| Seedance 2.5 | 1080p, 5 s | 31,324 | 5.70 | **6,265** |
| Seedance 2.5 Flash | 720p, 5 s | 9,162 | 1.67 | 1,832 |
| Seedance 2.5 Flash | 480p, 5 s | 4,260 | 0.77 | **852** |
| Seedance 2.0 Mini | 720p, 5 s | 4,581 | 0.83 | 916 |
| Seedream 5.5 | 1 image, 2K 16:9 | 98 | 0.02 | — |
| Creatify Aurora 2 / Sync 3 / LTX audio-to-video | — | **cannot be priced yet** | | they need the image/audio/video inputs wired before `estimate_only` works |

**Implication.** One 5-second 720p Seedance shot costs about 10% of the remaining monthly credits. A
3½-minute video made entirely of 720p Seedance footage would cost about 590k credits, more than four times
the balance. The architecture is therefore built around reuse, stills, Flash drafts and a strict
batch-approval gate. See [COST_MODEL.md](COST_MODEL.md).

## Other video models available (not used by default)
Veo 3.1 (+fast/lite), Gemini Omni Flash 1.x, Kling 2.5–4.0 (+motion control/edit), FLUX 3 video, Wan 2.5/2.6,
MiniMax H3 (+lipsync), LTX 2 (+audio-to-video), Runway Gen-4/4.5/Aleph 2/Act-Two/Ruby, HeyGen Avatar 4/6,
OmniHuman 1.5, VEED lipsync/Fabric, Topaz video upscale, video background removal.

## How to re-run this audit (agent)
1. `account_get_usage`: remaining = `character_limit - character_count`.
2. `creative_get_flow_node_types`: confirm the model ids in `config/models.json` still exist.
3. `creative_get_model_schema` for every model in `config/models.json`.
4. Price each template node on the pipeline flow with `creative_run_flow_nodes(estimate_only=true)`, then update
   `credits_per_second` in `config/models.json`.
