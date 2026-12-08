# Production plan

## Done (no credits spent)
- MCP audit: tools, model schemas, prompting guides, live prices via `estimate_only` → [TOOL_AUDIT.md](TOOL_AUDIT.md)
- Pipeline flow on ElevenCreative: `nr8MluWTBPKli0xbio7T` (pricing templates only, never run)
- Python pipeline, Remotion compositions, spend guard, ledger, tests passing on a synthetic song
  (tempo 119.97 vs 120 true, exact section boundaries, audio correlation with master 0.9999)

## Needed from you to start Gate 1
1. **Master WAV** (lossless, final mix) and **lyrics**: `.lrc` with timestamps if possible, otherwise `.txt` with
   `[Verse]`/`[Chorus]` headers. Optional: an isolated **vocal stem** (better phrase detection, better Aurora lip-sync).
   Delivery options: commit to the working branch (WAV < 100 MB), share a Google Drive file, or give a direct
   https link.
2. **Approved characters and style**: existing reference art, or a written description to build references from
   at Gate 2. Include names, look, wardrobe, and environments.
3. **Story intent**: a logline and what should happen in each section (or let Claude draft the arc for Gate 1).
4. **Budget decision** (see [COST_MODEL.md](COST_MODEL.md)): the balance is ≈134.5k credits/month, and a typical full
   video in the hybrid plan costs about 125k first takes. Choose: hybrid in one month, split over two months, or top up.

## Then
| Gate | Deliverable from Claude | Credits |
|---|---|---|
| 1 | `analysis.json`, `storyboard.json`, animatic (storyboard cards on the master, beat ticks), section/lyric timing report | 0 |
| 2 | Reference sheet per character/environment (your art, or a Seedream batch you approve, ≈100 per image) | ~0–1,000 |
| 3 | Experiment batch estimate with real `estimate_only` numbers (Aurora priced once the vocal segment is on the flow) | 0 |
| 4 | 15 s test: verse→chorus, 1 Seedance + 2 Aurora shots + reuse, rendered with the master | ~15k–34k |
| 5 | Production batches by section, each estimated and approved separately; per-scene review | per batch |
| 6 | Full draft render with review overlay | 0 |
| 7 | 1920×1080 final; 1080×1920 Reel if requested | 0 (+ any vertical hero generations you approve) |

## Risks and mitigations
| Risk | Mitigation |
|---|---|
| Credit balance is far below "all-video" cost | reuse, stills, Flash drafts, 720p + upscale, `--budget` downgrade, batch caps |
| Aurora/Sync price unknown until inputs are wired | conservative 2,800/s placeholder, then real estimate at Gate 3 |
| No local-file upload tool in this MCP session | web upload + `creative_get_available_assets`, or direct https URLs ([MANUAL_FALLBACK.md](MANUAL_FALLBACK.md)) |
| Identity drift between shots | Gate 2 refs as `reference_images` on every shot, short identity cue, consistency language, Sync 3 instead of regeneration for mouth-only fixes |
| Auto section labels/downbeat wrong on unusual songs | Gate 1 review in the animatic; `--downbeat-offset`, `--sections`, manual relabel |
| Upscaling 720p to 1080p softens detail | hero shots at 1080p or Topaz upscale as separately approved batches |
