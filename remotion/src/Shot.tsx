import { Video } from "@remotion/media";
import React from "react";
import { AbsoluteFill, Easing, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import type { Clip } from "./types";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

/** One storyboard scene. Generated clip audio is always muted: the master is the only sound. */
export const Shot: React.FC<{
  clip: Clip;
  /** frames this shot starts early to cross-fade over the previous one */
  lead: number;
  objectPosition?: string;
  fit?: "cover" | "contain";
}> = ({ clip, lead, objectPosition = "50% 50%", fit = "cover" }) => {
  const frame = useCurrentFrame();
  const total = clip.durationInFrames + lead;

  if (clip.kind === "video" && clip.src) {
    return (
      <AbsoluteFill>
        <Video
          src={staticFile(clip.src)}
          muted
          trimBefore={Math.max(0, clip.trimBeforeFrames - lead)}
          objectFit={fit}
          style={{ width: "100%", height: "100%", objectPosition }}
        />
      </AbsoluteFill>
    );
  }

  if (clip.kind === "still" && clip.src) {
    // Ken Burns: slow push-in with a gentle drift, direction alternates per scene
    const dir = parseInt(clip.id.replace(/\D/g, ""), 10) % 2 === 0 ? 1 : -1;
    return (
      <AbsoluteFill style={{ overflow: "hidden" }}>
        <Img
          src={staticFile(clip.src)}
          style={{
            width: "100%",
            height: "100%",
            objectFit: fit,
            objectPosition,
            scale: interpolate(frame, [0, total], [1.04, 1.16], { ...clamp, easing: Easing.inOut(Easing.sin) }),
            translate: interpolate(frame, [0, total], ["0% 0%", `${dir * 2.5}% -1.5%`], {
              ...clamp,
              easing: Easing.inOut(Easing.sin),
            }),
          }}
        />
      </AbsoluteFill>
    );
  }

  return <StoryboardCard clip={clip} />;
};

/** Zero-cost animatic card for scenes that have no footage yet. */
export const StoryboardCard: React.FC<{ clip: Clip }> = ({ clip }) => {
  const hue = { narrative: 210, performance: 330, still: 40, reuse: 120 }[clip.strategy] ?? 0;
  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(135deg, hsl(${hue} 35% 14%), hsl(${hue} 30% 6%))`,
        color: "white",
        fontFamily: "Inter, Helvetica, Arial, sans-serif",
        padding: "6%",
        justifyContent: "center",
        gap: 18,
      }}
    >
      <div style={{ fontSize: 54, fontWeight: 700 }}>{clip.card.title}</div>
      <div style={{ fontSize: 34, opacity: 0.85 }}>{clip.card.shot}</div>
      <div style={{ fontSize: 34 }}>{clip.card.action}</div>
      <div style={{ fontSize: 22, opacity: 0.55, maxWidth: "90%", lineHeight: 1.35 }}>{clip.card.prompt}</div>
    </AbsoluteFill>
  );
};
