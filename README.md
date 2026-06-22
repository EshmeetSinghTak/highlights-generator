---
title: Highlights Generator
emoji: 🎬
colorFrom: blue
colorTo: indigo
sdk: streamlit
app_file: app.py
pinned: false
---

# Highlights Generator

A Streamlit app that auto-generates a video highlights reel by fusing **crowd-noise spikes** (librosa) and **high-motion moments** (OpenCV optical flow), then cutting + concatenating segments with **ffmpeg**.

> The YAML block above configures a free [Hugging Face Space](https://huggingface.co/spaces). Pushing this repo to a Streamlit-SDK Space deploys it automatically. `packages.txt` installs the `ffmpeg` system binary; `requirements.txt` installs the Python deps.

## Handling large / whole-match videos

Long videos are expensive in three ways: upload memory, analysis memory, and CPU time. This app keeps them tractable on a **free** tier:

- **Analysis proxy** — `proxy.py` transcodes the upload once into a tiny 240p / 15 fps / 16 kHz clip. All detection runs on the proxy (fast, low memory); timestamps map 1:1 back to the original.
- **Cheap, accurate cutting** — `video_cutter.py` cuts the full-quality original, re-encoding only the *highlight seconds* (not the whole match), so assembly stays fast and frame-accurate regardless of source size. A **Fast cut** option switches to `ffmpeg -c copy` (instant, but keyframe-snapped).
- **Cheap re-runs** — the proxy is cached per upload, so tweaking sliders re-analyzes instantly without rebuilding it.
- **Paste a URL instead of uploading** — the **From URL** source downloads the video server-side with `yt-dlp`, so multi-GB matches never pass through the browser.
- **Deploy on Hugging Face Spaces** (free CPU ≈ 16 GB RAM) rather than Streamlit Community Cloud (≈ 1 GB) for the memory headroom whole matches need.

See **[DEPLOY.md](DEPLOY.md)** for step-by-step free deployment instructions.

## How it works

```
video ─┬─► ffmpeg → wav → librosa RMS → audio peak times
       │
       └─► OpenCV → Farneback optical flow → motion peak times
                                │
                                ▼
            combiner (bin → normalize → weighted sum → threshold → pad → merge)
                                │
                                ▼
                     ffmpeg-python (trim + concat) → highlights.mp4
```

## Setup (Windows)

1. Install **ffmpeg** and make sure it's on your `PATH` (`ffmpeg -version` should work in a new terminal).
2. Create and activate a virtualenv:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. Install Python deps:

   ```powershell
   pip install -r requirements.txt
   ```

## Run

```powershell
streamlit run app.py
```

Upload a video, tweak the sensitivity sliders in the sidebar, click **Generate highlights**, then preview and download.

## Project layout

```
highlights-generator/
├── app.py                      # Streamlit UI
├── requirements.txt
├── README.md
└── highlights/
    ├── __init__.py
    ├── proxy.py                # ffmpeg → small low-res analysis proxy
    ├── audio_analyzer.py       # librosa RMS → audio peaks
    ├── motion_analyzer.py      # OpenCV Farneback → motion peaks
    ├── combiner.py             # signal fusion → segments
    └── video_cutter.py         # ffmpeg stream-copy cut + concat
```

## Tuning tips

- **Too many cuts?** Raise the audio/motion sensitivity sliders, raise the highlight score threshold.
- **Too few cuts?** Lower them; lower the score threshold; reduce min-segment length.
- **Slow processing?** Increase `sample every N frames` (motion is the bottleneck).
- **Jumpy reel?** Increase `pad before` / `pad after` and `merge gap`.

## Notes

- librosa decodes audio via a temporary 16 kHz mono WAV extracted by ffmpeg — ample for crowd-noise energy and small in memory for long videos.
- Optical flow runs on 320 px-wide frames; mean magnitude is roughly scale-invariant for relative spikes.
- The reel is assembled from the original. By default only the highlight seconds are re-encoded (`libx264 + faststart`) — frame-accurate and cheap because the output is short. Ticking **Fast cut** switches to `ffmpeg -c copy` (instant, no re-encode) at the cost of keyframe-snapped boundaries.
- Uploaded filenames are sanitized before use to prevent path traversal and argv-flag injection into ffmpeg.
