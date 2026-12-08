import { Audio } from "@remotion/media";
import React from "react";
import { AbsoluteFill, Easing, interpolate, Sequence, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { Overlays } from "./Overlays";
import { Shot } from "./Shot";
import type { Clip, VideoProps } from "./types";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

/** Frames a clip starts before its cut point so it can cross-fade over the previous shot. */
export const leadFrames = (clip: Clip, index: number) =>
  index > 0 && clip.transitionIn.type === "crossfade" ? Math.min(clip.transitionIn.frames, clip.from) : 0;

/** Opacity / flash / fade envelopes applied at a clip's edges. */
export const TransitionEnvelope: React.FC<{ clip: Clip; lead: number; children: React.ReactNode }> = ({
  clip,
  lead,
  children,
}) => {
  const frame = useCurrentFrame();
  const t = clip.transitionIn;
  const out = clip.transitionOut;
  const end = clip.durationInFrames + lead;
  const opacity =
    t.type === "crossfade" && lead > 0
      ? interpolate(frame, [0, lead], [0, 1], { ...clamp, easing: Easing.inOut(Easing.quad) })
      : 1;
  const fadeIn = t.type === "fade_in" || t.type === "dip_to_black" ? interpolate(frame, [0, t.frames], [1, 0], clamp) : 0;
  const fadeOut = out && (out.type === "fade_out" || out.type === "dip_to_black")
    ? interpolate(frame, [end - out.frames, end], [0, 1], clamp)
    : 0;
  const flash = t.type === "flash" ? interpolate(frame, [0, Math.max(1, t.frames)], [0.9, 0], clamp) : 0;
  const whipBlur = t.type === "whip" ? interpolate(frame, [0, Math.max(1, t.frames)], [40, 0], clamp) : 0;

  return (
    <AbsoluteFill style={{ opacity }}>
      <AbsoluteFill style={{ filter: whipBlur ? `blur(${whipBlur}px)` : undefined }}>{children}</AbsoluteFill>
      {flash > 0 ? <AbsoluteFill style={{ backgroundColor: "white", opacity: flash }} /> : null}
      {fadeIn + fadeOut > 0 ? (
        <AbsoluteFill style={{ backgroundColor: "black", opacity: Math.min(1, fadeIn + fadeOut) }} />
      ) : null}
    </AbsoluteFill>
  );
};

/** 16:9 YouTube master. Cuts sit on the storyboard's bar-aligned frames; audio is the untouched master. */
export const MusicVideo: React.FC<VideoProps> = ({ timeline, draft, showLyrics }) => {
  const { fps } = useVideoConfig();
  if (!timeline) {
    return <AbsoluteFill style={{ backgroundColor: "black" }} />;
  }
  return (
    <AbsoluteFill style={{ backgroundColor: "black" }}>
      {timeline.clips.map((clip, i) => {
        const lead = leadFrames(clip, i);
        return (
          <Sequence
            key={clip.id}
            name={`${clip.id} ${clip.section}`}
            from={clip.from - lead}
            durationInFrames={clip.durationInFrames + lead}
            premountFor={fps}
          >
            <TransitionEnvelope clip={clip} lead={lead}>
              <Shot
                clip={clip}
                lead={lead}
                objectPosition={`${(clip.reel.focus_x ?? 0.5) * 100}% ${(clip.reel.focus_y ?? 0.5) * 100}%`}
              />
            </TransitionEnvelope>
          </Sequence>
        );
      })}
      <Overlays timeline={timeline} draft={draft} showLyrics={showLyrics} vertical={false} />
      <Audio src={staticFile(timeline.audio)} />
    </AbsoluteFill>
  );
};
