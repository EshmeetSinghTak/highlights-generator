from __future__ import annotations

from pathlib import Path

import ffmpeg


def build_highlights_reel(
    input_path: str,
    segments: list[tuple[float, float]],
    output_path: str,
) -> str:
    if not segments:
        raise ValueError("No highlight segments to assemble.")

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    src = ffmpeg.input(input_path)
    streams = []
    for start, end in segments:
        v = src.video.filter("trim", start=start, end=end).filter("setpts", "PTS-STARTPTS")
        a = src.audio.filter("atrim", start=start, end=end).filter("asetpts", "PTS-STARTPTS")
        streams.extend([v, a])

    joined = ffmpeg.concat(*streams, v=1, a=1, n=len(segments)).node
    out = ffmpeg.output(
        joined[0], joined[1], output_path,
        vcodec="libx264", acodec="aac", preset="veryfast", movflags="+faststart",
    )
    out.overwrite_output().run(quiet=True)
    return output_path
