# Cost model and credit strategy

Planning rates come from `config/models.json`, measured with `estimate_only` (see [TOOL_AUDIT.md](TOOL_AUDIT.md)).
**Gate 3 always uses real `estimate_only` numbers for the exact nodes in the batch**, never the planning rates alone.

## Rates (credits per generated second)

| | 480p | 720p | 1080p |
|---|---:|---:|---:|
| Seedance 2.5 | 1,302 | 2,801 | 6,265 |
| Seedance 2.5 Flash | 852 | 1,832 | — |
| Seedance 2.0 Mini | — | 916 | — |
| Aurora 2 / Sync 3 | unpriced. Planned at a conservative **2,800/s** placeholder until the first `estimate_only` with real inputs |
| Seedream 5.5 still | 98 per image |

Account balance at audit: **≈134,500 credits**, refreshed monthly.

## What a full song costs (3:30, 120 BPM)

| Plan | What is generated | Credits (first takes) |
|---|---|---:|
| A: everything Seedance 720p | 210 s of video | ~588,000 |
| B: storyboard default | Seedance 720p verses (~115 s), Aurora on chorus 1 (~25 s, later choruses reuse it), stills for intro/outro | ~390,000 |
| C: **hybrid (recommended for this account)** | Seedance 720p on ~20 s of hero moments, Flash 480p on ~30 s of B-roll, Aurora on ~15 s of unique sung lines, ~25 Seedream stills animated in Remotion, everything else reused or recut | **~125,000** |

Plan C fits one month of credits but leaves almost nothing for retries. Realistic options:
1. Split production across two credit months (Gate 5 scenes from month 1 are kept, since approved clips are never
   regenerated).
2. Top up credits for the production batch.
3. Push more scenes to `still` with `lumitale storyboard --budget <credits>`, which downgrades the
   lowest-energy narrative scenes first.

## Built-in levers (in order of impact)

1. **Reuse.** A repeated chorus with identical lyrics reuses the first chorus's performance footage
   (`strategy: reuse`, 0 credits). A long take can also be recut into several shots.
2. **Stills.** A Seedream keyframe with a Remotion Ken Burns/parallax move costs ~100 credits, versus ~11,000 for a
   4 s video. Good for intros, outros, breakdowns and lyric moments.
3. **Resolution.** Generate at 720p (or 480p for B-roll) and upscale in the 1080p render. 1080p generation costs
   2.2× as much as 720p. Upscale only the hero shots (Topaz video upscale is available but unpriced).
4. **Exact durations.** Scenes are bar-aligned and generated at `ceil(duration)` with a 2-frame tolerance, and
   handles are 0 by default (each 0.5 s handle on a 4 s shot adds 25%).
5. **Draft model first.** Test a prompt on Seedance 2.5 Flash 480p (~3,400 credits for 4 s) before the 720p take.
6. **No accidental regeneration.** Approved scenes are refused by `batch create` unless
   `--force --reason` is given, and the reason is logged.
7. **Retry budget.** Reports show first-take cost and ×1.3 for retries. Nothing auto-retries: a failed or rejected
   take is logged and the retry goes into a new, approved batch.

## Gate 4 experiment (15 s) — planning estimate

Default window: the last verse shot plus the first chorus shots (one Seedance narrative shot, two Aurora singing
shots and one reuse), so the test proves beat-cut, transition, identity and lip-sync together.

| Option | Narrative shot | Singing shots (2 × 4 s) | Est. credits |
|---|---|---|---:|
| Full quality | Seedance 2.5 720p, 4 s = 11,203 | Aurora 2 720p (placeholder 22,400) | ~33,600 |
| Lean | Seedance 2.5 Flash 480p, 4 s = 3,408 | Aurora 2 480p (placeholder ~11,200) | ~14,600 |
| Plus references (Gate 2) | 6–10 Seedream character/env stills | | ~600–1,000 |

The Aurora figures are placeholders. Once the vocal segment is on the flow, the Gate 3 estimate replaces them
with the real price.
