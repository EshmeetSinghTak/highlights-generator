from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path


def build_highlights_reel(
    input_path: str,
    segments: list[tuple[float, float]],
    output_path: str,
    reencode: bool = False,
) -> str:
    """Cut `segments` out of `input_path` and concatenate them into one reel.

    By default uses **stream copy** (`-c copy`): ffmpeg seeks and copies the
    encoded packets without re-encoding, so assembling a reel from a multi-GB
    match takes seconds and almost no CPU. The trade-off is that each cut snaps
    to the nearest preceding keyframe (a fraction of a second early), which is
    fine for highlights.

    Set `reencode=True` for frame-accurate cuts (slower, CPU-heavy) when exact
    boundaries matter more than speed.
    """
    if not segments:
        raise ValueError("No highlight segments to assemble.")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    work = Path(tempfile.mkdtemp(prefix="hl_cut_"))
    seg_files: list[Path] = []

    for idx, (start, end) in enumerate(segments):
        seg = work / f"seg_{idx:04d}.mp4"
        duration = max(0.0, end - start)
        if reencode:
            cmd = [
                "ffmpeg", "-y",
                "-ss", f"{start:.3f}", "-t", f"{duration:.3f}",
                "-i", input_path,
                "-c:v", "libx264", "-preset", "veryfast",
                "-c:a", "aac", "-movflags", "+faststart",
                str(seg),
            ]
        else:
            # Input seeking (-ss before -i) + stream copy = fast, no re-encode.
            cmd = [
                "ffmpeg", "-y",
                "-ss", f"{start:.3f}", "-t", f"{duration:.3f}",
                "-i", input_path,
                "-c", "copy", "-avoid_negative_ts", "make_zero",
                str(seg),
            ]
        subprocess.run(cmd, check=True, capture_output=True)
        seg_files.append(seg)

    # Concatenate the cut segments with the concat demuxer (also stream copy).
    list_file = work / "concat.txt"
    list_file.write_text(
        "".join(f"file '{p.as_posix()}'\n" for p in seg_files),
        encoding="utf-8",
    )
    concat_cmd = [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", str(list_file),
        "-c", "copy", "-movflags", "+faststart",
        str(out),
    ]
    subprocess.run(concat_cmd, check=True, capture_output=True)
    return str(out)
