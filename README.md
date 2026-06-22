# Highlights Generator

A Streamlit app that auto-generates a video highlights reel by fusing **crowd-noise spikes** (librosa) and **high-motion moments** (OpenCV optical flow), then cutting + concatenating segments with **ffmpeg-python**.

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
    ├── audio_analyzer.py       # librosa RMS → audio peaks
    ├── motion_analyzer.py      # OpenCV Farneback → motion peaks
    ├── combiner.py             # signal fusion → segments
    └── video_cutter.py         # ffmpeg-python trim + concat
```

## Tuning tips

- **Too many cuts?** Raise the audio/motion sensitivity sliders, raise the highlight score threshold.
- **Too few cuts?** Lower them; lower the score threshold; reduce min-segment length.
- **Slow processing?** Increase `sample every N frames` (motion is the bottleneck).
- **Jumpy reel?** Increase `pad before` / `pad after` and `merge gap`.

## Notes

- librosa decodes audio via a temporary 22.05 kHz mono WAV extracted by ffmpeg — faster and more portable on Windows than letting librosa decode the video directly.
- Optical flow runs on 320 px-wide frames; mean magnitude is roughly scale-invariant for relative spikes.
- The reel is re-encoded with `libx264 + faststart` so it streams immediately in Streamlit's player.
