from __future__ import annotations

import ipaddress
import re
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import streamlit as st

from highlights import (
    build_analysis_proxy,
    build_highlights_reel,
    combine_signals,
    detect_audio_peaks,
    detect_motion_peaks,
)

# Whole-match videos are big and slow to process on a free CPU. Above this we
# still allow it, but warn the user it may be slow / memory-hungry.
SOFT_SIZE_WARN_MB = 300
PREVIEW_MAX_MB = 60  # don't stream huge originals back into the browser player

st.set_page_config(page_title="Highlights Generator", page_icon="🎬", layout="wide")
st.title("🎬 Highlights Generator")
st.caption("Audio crowd-noise + optical-flow motion → auto highlight reel.")

with st.sidebar:
    st.header("Detection settings")
    audio_thresh = st.slider("Audio sensitivity (z-score)", 0.5, 3.0, 1.5, 0.1)
    motion_thresh = st.slider("Motion sensitivity (z-score)", 0.5, 3.0, 1.2, 0.1)
    sample_every = st.slider("Motion: sample every N frames", 1, 15, 3)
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
    st.divider()
    fast_cut = st.checkbox(
        "Fast cut (no re-encode)", value=False,
        help="Off (default): frame-accurate cuts — only the highlight seconds "
             "are re-encoded, so it stays cheap even for a whole match. "
             "On: stream-copy (instant) but cuts snap to keyframes and may "
             "overshoot on videos with sparse keyframes.",
    )


def _safe_name(name: str) -> str:
    """Strip any directory components and unsafe characters from an upload's
    filename, so it can't escape the temp dir or smuggle an argv flag into
    ffmpeg (e.g. a name starting with '-')."""
    base = Path(name).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).lstrip("-")
    return cleaned or "upload.mp4"


def _assert_safe_url(url: str) -> None:
    """Reject anything that isn't a public http(s) URL.

    Beyond the scheme check (which also stops the URL being read as a yt-dlp
    flag), this resolves the host and refuses private / loopback / link-local /
    reserved addresses — blocking SSRF to internal services and cloud metadata
    endpoints (e.g. 169.254.169.254).

    Note: this is a best-effort pre-flight check; it does not fully close
    DNS-rebinding or redirect-to-internal gaps, which would need a pinned
    resolver or egress proxy. Adequate for a public hobby deployment.
    """
    parsed = urlparse(url)
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError("URL must start with http:// or https://")
    host = (parsed.hostname or "").rstrip(".")
    if not host:
        raise ValueError("URL has no host.")
    try:
        infos = socket.getaddrinfo(host, parsed.port, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise ValueError("Could not resolve the URL's host.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (ip.is_private or ip.is_loopback or ip.is_link_local
                or ip.is_reserved or ip.is_multicast or ip.is_unspecified):
            raise ValueError("Refusing to fetch a non-public address.")


def _download_url(url: str, dest_dir: Path) -> str:
    """Download a video from a URL with yt-dlp into `dest_dir`, returning the
    local path. Validates the URL is public first (see `_assert_safe_url`)."""
    url = url.strip()
    _assert_safe_url(url)
    out_tmpl = str(dest_dir / "download.%(ext)s")
    cmd = [
        sys.executable, "-m", "yt_dlp",   # use the venv's yt-dlp regardless of PATH
        "-f", "bv*+ba/b",                 # best video+audio, else best single file
        "--merge-output-format", "mp4",
        "--no-playlist",
        "-o", out_tmpl,
        "--", url,
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    files = sorted(dest_dir.glob("download.*"))
    if not files:
        raise RuntimeError("Download produced no file.")
    return str(files[0])


# ── 1. Choose a source ────────────────────────────────────────────────
src_mode = st.radio(
    "Source", ["Upload file", "From URL"], horizontal=True,
    help="Paste a URL to avoid uploading multi-GB matches through the browser — "
         "the server downloads it directly.",
)

source_id: str | None = None
uploaded = None
url = ""
if src_mode == "Upload file":
    uploaded = st.file_uploader("Upload a video", type=["mp4", "mov", "mkv", "avi"])
    if uploaded:
        source_id = f"upload:{_safe_name(uploaded.name)}:{len(uploaded.getbuffer())}"
else:
    url = st.text_input("Video URL", placeholder="https://…  (YouTube, direct link, etc.)")
    if url.strip():
        source_id = f"url:{url.strip()}"

if not source_id:
    st.info(
        "Provide a match video to begin. Large sources are supported, but on a "
        "free server processing time scales with video length — a full match "
        "can take several minutes. The first analysis builds a small proxy; "
        "after that, tweaking sliders re-analyzes almost instantly."
    )
    st.stop()

# ── 2. Materialize the source locally (cached per source across reruns) ──
if st.session_state.get("source_id") != source_id:
    tmpdir = Path(tempfile.mkdtemp(prefix="hl_"))
    try:
        if uploaded is not None:
            in_path = tmpdir / _safe_name(uploaded.name)
            if not in_path.resolve().is_relative_to(tmpdir.resolve()):
                st.error("Invalid file name.")
                st.stop()
            in_path.write_bytes(uploaded.getvalue())
        else:
            with st.status("Downloading video (yt-dlp)…", expanded=False) as s:
                in_path = Path(_download_url(url, tmpdir))
                s.update(label="Download complete ✓", state="complete")
    except ValueError as e:
        st.error(str(e))
        st.stop()
    except subprocess.CalledProcessError:
        # Don't surface yt-dlp's stderr to the client — it can echo fetched
        # response bodies / internal details. Keep it server-side only.
        st.error("Download failed. Check the URL is a public, supported video link.")
        st.stop()
    st.session_state.update(
        source_id=source_id, tmpdir=str(tmpdir), in_path=str(in_path), proxy_path=None
    )

in_path = Path(st.session_state["in_path"])
tmpdir = Path(st.session_state["tmpdir"])
size_mb = in_path.stat().st_size / (1024 * 1024)

if size_mb > SOFT_SIZE_WARN_MB:
    st.warning(
        f"This video is **{size_mb:.0f} MB**. Processing may be slow and memory "
        "intensive on a free tier. If it stalls, try a shorter clip or a "
        "lower-resolution source."
    )

if size_mb <= PREVIEW_MAX_MB:
    st.video(str(in_path))
else:
    st.caption(f"▶️ Source preview skipped ({size_mb:.0f} MB — too large to stream back).")

if st.button("Generate highlights", type="primary"):
    # 1) Build a small analysis proxy once per upload (cached in session).
    if not st.session_state.get("proxy_path"):
        with st.status("Building analysis proxy (downscaling for speed)…", expanded=False) as s:
            proxy = build_analysis_proxy(str(in_path), str(tmpdir / "proxy.mp4"))
            st.session_state["proxy_path"] = proxy
            s.update(label="Proxy ready ✓", state="complete")
    proxy_path = st.session_state["proxy_path"]

    col1, col2 = st.columns(2)
    with col1:
        with st.status("Analyzing audio (librosa)…", expanded=False) as s:
            audio_peaks, _audio_score, duration = detect_audio_peaks(
                proxy_path, threshold_std=audio_thresh
            )
            s.update(label=f"Audio: {len(audio_peaks)} peaks · duration {duration:.1f}s",
                     state="complete")

    with col2:
        with st.status("Analyzing motion (OpenCV optical flow)…", expanded=False) as s:
            progress = st.progress(0.0)
            motion_peaks, _motion_score, _times = detect_motion_peaks(
                proxy_path,
                sample_every_n_frames=sample_every,
                threshold_std=motion_thresh,
                progress_cb=lambda p: progress.progress(p),
            )
            progress.progress(1.0)
            s.update(label=f"Motion: {len(motion_peaks)} peaks", state="complete")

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
            # Cut from the FULL-QUALITY original, not the proxy.
            out_path = tmpdir / "highlights.mp4"
            build_highlights_reel(
                str(in_path), segments, str(out_path), reencode=not fast_cut
            )
            s.update(label="Reel built ✓", state="complete")

        st.success("Highlights reel ready.")
        st.video(str(out_path))
        st.download_button(
            "⬇️ Download highlights.mp4",
            data=out_path.read_bytes(),
            file_name="highlights.mp4",
            mime="video/mp4",
        )
