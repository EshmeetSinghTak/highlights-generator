from __future__ import annotations

import subprocess
from pathlib import Path


def build_analysis_proxy(
    src_path: str,
    out_path: str,
    height: int = 240,
    fps: int = 15,
    audio_sr: int = 16000,
) -> str:
    """Transcode the source into a small low-res / low-fps proxy used ONLY for
    detection.

    The proxy keeps the exact same timeline as the source, so any highlight
    timestamps found on the proxy map 1:1 back onto the full-quality original
    for cutting. This is the key to handling whole-match videos on a free tier:

    - Detection decodes tiny 240p frames + a 16 kHz mono track instead of full
      HD + 48 kHz stereo, slashing memory and CPU.
    - The expensive full-res decode happens once (here), after which the user
      can re-tune sliders and re-analyze the proxy almost instantly.
    - Cutting still uses the untouched original, so output quality is preserved.
    """
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-i", src_path,
        "-vf", f"scale=-2:{height},fps={fps}",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30",
        "-ac", "1", "-ar", str(audio_sr), "-c:a", "aac",
        "-movflags", "+faststart",
        str(out),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return str(out)
