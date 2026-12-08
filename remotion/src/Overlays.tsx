import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import type { Timeline } from "./types";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

/** Lyric captions + the review overlay used for the Gate 6 draft. */
export const Overlays: React.FC<{ timeline: Timeline; draft: boolean; showLyrics: boolean; vertical: boolean }> = ({
  timeline,
  draft,
  showLyrics,
  vertical,
}) => {
  const frame = useCurrentFrame();
  const line = showLyrics ? timeline.lyrics.find((l) => frame >= l.from && frame < l.to) : undefined;
  const clip = timeline.clips.find((c) => frame >= c.from && frame < c.from + c.durationInFrames);
  const lastBeat = [...timeline.beats].reverse().find((b) => b <= frame) ?? -100;
  const isBar = timeline.bars.includes(lastBeat);

  return (
    <AbsoluteFill style={{ pointerEvents: "none", fontFamily: "Inter, Helvetica, Arial, sans-serif" }}>
      {line ? (
        <AbsoluteFill style={{ justifyContent: "flex-end", alignItems: "center", paddingBottom: vertical ? "22%" : "7%" }}>
          <div
            style={{
              color: "white",
              fontSize: vertical ? 64 : 52,
              fontWeight: 700,
              textAlign: "center",
              maxWidth: "86%",
              textShadow: "0 2px 18px rgba(0,0,0,0.8)",
              opacity: interpolate(frame, [line.from, line.from + 6, line.to - 6, line.to], [0, 1, 1, 0], clamp),
            }}
          >
            {line.text}
          </div>
        </AbsoluteFill>
      ) : null}

      {draft ? (
        <>
          <div
            style={{
              position: "absolute",
              top: 24,
              left: 24,
              padding: "8px 14px",
              background: "rgba(0,0,0,0.6)",
              color: "white",
              fontSize: 26,
              borderRadius: 8,
            }}
          >
            {clip ? `${clip.id} · ${clip.section} · ${clip.strategy} · ${clip.approved ? "APPROVED" : clip.kind === "placeholder" ? "NO FOOTAGE" : "unapproved take"}` : ""}
          </div>
          <div
            style={{
              position: "absolute",
              top: 30,
              right: 30,
              width: isBar ? 34 : 22,
              height: isBar ? 34 : 22,
              borderRadius: "50%",
              background: isBar ? "#ff3b6b" : "white",
              opacity: interpolate(frame - lastBeat, [0, 8], [1, 0], clamp),
            }}
          />
          <div
            style={{
              position: "absolute",
              bottom: 24,
              right: 30,
              color: "rgba(255,255,255,0.35)",
              fontSize: 64,
              fontWeight: 900,
              letterSpacing: 8,
            }}
          >
            DRAFT
          </div>
        </>
      ) : null}
    </AbsoluteFill>
  );
};
