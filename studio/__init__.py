"""LumiTale Music Video Studio - reusable music-video production pipeline.

The Python package owns everything deterministic and free (audio analysis,
storyboard data, FFmpeg segmenting, prompt assembly, cost estimation, the
generation ledger, approval gates and the Remotion timeline export).

Paid generation happens in ElevenCreative, driven either by an agent through
the ElevenLabs MCP server or manually in the web app. Either way the request
is produced here as a *job spec* and the result is recorded back into the
ledger, so the project folder is always the source of truth.
"""

__version__ = "0.1.0"
