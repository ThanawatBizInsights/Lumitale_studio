// Mirrors the JSON written by `lumitale timeline` (studio/timeline.py).

export type TransitionType = "cut" | "crossfade" | "flash" | "whip" | "fade_in" | "fade_out" | "dip_to_black";

export type Transition = { type: TransitionType; frames: number };

export type ReelSettings = {
  mode?: "crop" | "letterbox" | "vertical_generation";
  focus_x?: number;
  focus_y?: number;
  vertical_src?: string | null;
};

export type Clip = {
  id: string;
  section: string;
  strategy: "narrative" | "performance" | "still" | "reuse";
  from: number;
  durationInFrames: number;
  src: string | null;
  kind: "video" | "still" | "placeholder";
  approved: boolean;
  trimBeforeFrames: number;
  transitionIn: Transition;
  transitionOut?: Transition | null;
  motion?: string | null;
  card: { title: string; shot: string; action: string; prompt: string };
  reel: ReelSettings;
};

export type Timeline = {
  projectId: string;
  title: string | null;
  fps: number;
  durationInFrames: number;
  audio: string;
  tempoBpm: number;
  beats: number[];
  bars: number[];
  sections: { name: string; from: number; to: number }[];
  lyrics: { text: string; from: number; to: number }[];
  clips: Clip[];
};

export type VideoProps = {
  projectId: string;
  /** Draft overlay: scene ids, approval state, beat ticks, DRAFT watermark (Gate 6). */
  draft: boolean;
  /** Burn lyric captions in (off by default for YouTube, on for the Reel). */
  showLyrics: boolean;
  timeline: Timeline | null;
};
