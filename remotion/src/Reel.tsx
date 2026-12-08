import { Audio, Video } from "@remotion/media";
import React from "react";
import { AbsoluteFill, Sequence, staticFile, useVideoConfig } from "remotion";
import { leadFrames, TransitionEnvelope } from "./MusicVideo";
import { Overlays } from "./Overlays";
import { Shot } from "./Shot";
import type { Clip, VideoProps } from "./types";

/**
 * 9:16 Reel, composed separately rather than centre-cropped:
 *  - reel.mode "crop"      -> full-bleed crop around focus_x/focus_y (performance close-ups)
 *  - reel.mode "letterbox" -> blurred full-bleed backdrop + the full 16:9 frame + lyric space
 *  - reel.mode "vertical_generation" -> a separately generated 9:16 clip (reel.vertical_src)
 */
const ReelShot: React.FC<{ clip: Clip; lead: number }> = ({ clip, lead }) => {
  const mode = clip.reel.mode ?? "letterbox";
  const pos = `${(clip.reel.focus_x ?? 0.5) * 100}% ${(clip.reel.focus_y ?? 0.45) * 100}%`;

  if (mode === "vertical_generation" && clip.reel.vertical_src) {
    return (
      <Video src={staticFile(clip.reel.vertical_src)} muted objectFit="cover" style={{ width: "100%", height: "100%" }} />
    );
  }
  if (mode === "crop" || clip.kind === "placeholder") {
    return <Shot clip={clip} lead={lead} objectPosition={pos} fit="cover" />;
  }
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{ filter: "blur(40px) brightness(0.45)", scale: "1.2" }}>
        <Shot clip={clip} lead={lead} fit="cover" />
      </AbsoluteFill>
      <AbsoluteFill style={{ justifyContent: "center" }}>
        <div style={{ width: "100%", aspectRatio: "16 / 9", position: "relative" }}>
          <Shot clip={clip} lead={lead} fit="cover" />
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

export const Reel: React.FC<VideoProps> = ({ timeline, draft, showLyrics }) => {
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
              <ReelShot clip={clip} lead={lead} />
            </TransitionEnvelope>
          </Sequence>
        );
      })}
      <Overlays timeline={timeline} draft={draft} showLyrics={showLyrics} vertical />
      <Audio src={staticFile(timeline.audio)} />
    </AbsoluteFill>
  );
};
