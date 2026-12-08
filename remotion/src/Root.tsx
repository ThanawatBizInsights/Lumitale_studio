import React from "react";
import { CalculateMetadataFunction, Composition, staticFile } from "remotion";
import { MusicVideo } from "./MusicVideo";
import { Reel } from "./Reel";
import type { Timeline, VideoProps } from "./types";

// Pick the project at render time: --props='{"projectId":"my-song"}'
const defaults: VideoProps = { projectId: "demo", draft: true, showLyrics: false, timeline: null };

const loadTimeline: CalculateMetadataFunction<VideoProps> = async ({ props }) => {
  const res = await fetch(staticFile(`${props.projectId}/timeline.json`));
  if (!res.ok) {
    throw new Error(`No timeline for project "${props.projectId}". Run: python -m studio.cli timeline ${props.projectId}`);
  }
  const timeline = (await res.json()) as Timeline;
  return { durationInFrames: timeline.durationInFrames, fps: timeline.fps, props: { ...props, timeline } };
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="YouTube"
        component={MusicVideo}
        width={1920}
        height={1080}
        fps={30}
        durationInFrames={300}
        defaultProps={defaults}
        calculateMetadata={loadTimeline}
      />
      <Composition
        id="Reel"
        component={Reel}
        width={1080}
        height={1920}
        fps={30}
        durationInFrames={300}
        defaultProps={{ ...defaults, showLyrics: true }}
        calculateMetadata={loadTimeline}
      />
    </>
  );
};
