from __future__ import annotations

import tempfile
from pathlib import Path

import streamlit as st

from highlights import (
    build_highlights_reel,
    combine_signals,
    detect_audio_peaks,
    detect_motion_peaks,
)

st.set_page_config(page_title="Highlights Generator", page_icon="🎬", layout="wide")
st.title("🎬 Highlights Generator")
st.caption("Audio crowd-noise + optical-flow motion → auto highlight reel.")

with st.sidebar:
    st.header("Detection settings")
    audio_thresh = st.slider("Audio sensitivity (z-score)", 0.5, 3.0, 1.5, 0.1)
    motion_thresh = st.slider("Motion sensitivity (z-score)", 0.5, 3.0, 1.2, 0.1)
    sample_every = st.slider("Motion: sample every N frames", 1, 15, 5)
    st.divider()
    st.header("Reel assembly")
    audio_w = st.slider("Audio weight", 0.0, 1.0, 0.5, 0.05)
    motion_w = 1.0 - audio_w
    st.text(f"Motion weight: {motion_w:.2f}")
    score_thresh = st.slider("Highlight score threshold", 0.1, 1.0, 0.4, 0.05)
    pad_before = st.slider("Pad before (sec)", 0.0, 10.0, 2.0, 0.5)
    pad_after = st.slider("Pad after (sec)", 0.0, 10.0, 3.0, 0.5)
    merge_gap = st.slider("Merge gap (sec)", 0.0, 10.0, 1.5, 0.5)
    min_seg = st.slider("Min segment length (sec)", 0.5, 10.0, 2.0, 0.5)

uploaded = st.file_uploader("Upload a video", type=["mp4", "mov", "mkv", "avi"])

if uploaded:
    tmpdir = Path(tempfile.mkdtemp(prefix="hl_"))
    in_path = tmpdir / uploaded.name
    in_path.write_bytes(uploaded.getvalue())
    st.video(str(in_path))

    if st.button("Generate highlights", type="primary"):
        col1, col2 = st.columns(2)

        with col1:
            with st.status("Analyzing audio (librosa)…", expanded=False) as s:
                audio_peaks, _audio_score, duration = detect_audio_peaks(
                    str(in_path), threshold_std=audio_thresh
                )
                s.update(label=f"Audio: {len(audio_peaks)} peaks · duration {duration:.1f}s",
                         state="complete")

        with col2:
            with st.status("Analyzing motion (OpenCV optical flow)…", expanded=False) as s:
                progress = st.progress(0.0)
                motion_peaks, _motion_score, _times = detect_motion_peaks(
                    str(in_path),
                    sample_every_n_frames=sample_every,
                    threshold_std=motion_thresh,
                    progress_cb=lambda p: progress.progress(p),
                )
                progress.progress(1.0)
                s.update(label=f"Motion: {len(motion_peaks)} peaks",
                         state="complete")

        segments = combine_signals(
            audio_peak_times=audio_peaks,
            motion_peak_times=motion_peaks,
            duration=duration,
            audio_weight=audio_w,
            motion_weight=motion_w,
            score_threshold=score_thresh,
            pad_before=pad_before,
            pad_after=pad_after,
            merge_gap=merge_gap,
            min_segment_len=min_seg,
        )

        if not segments:
            st.warning("No highlights matched the current thresholds. Try lowering them.")
        else:
            st.subheader(f"Detected {len(segments)} highlight segments")
            total = sum(e - s for s, e in segments)
            st.write(f"Total reel length: **{total:.1f}s** (from a {duration:.1f}s source).")
            st.dataframe(
                {"#": list(range(1, len(segments) + 1)),
                 "start (s)": [round(s, 2) for s, _ in segments],
                 "end (s)":   [round(e, 2) for _, e in segments],
                 "len (s)":   [round(e - s, 2) for s, e in segments]},
                use_container_width=True,
            )

            with st.status("Cutting and merging with ffmpeg…", expanded=False) as s:
                out_path = tmpdir / "highlights.mp4"
                build_highlights_reel(str(in_path), segments, str(out_path))
                s.update(label="Reel built ✓", state="complete")

            st.success("Highlights reel ready.")
            st.video(str(out_path))
            st.download_button(
                "⬇️ Download highlights.mp4",
                data=out_path.read_bytes(),
                file_name="highlights.mp4",
                mime="video/mp4",
            )
else:
    st.info("Upload a video to begin. Tip: shorter clips (under ~5 min) run much faster.")
