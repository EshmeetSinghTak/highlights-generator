from __future__ import annotations

from typing import Callable

import cv2
import numpy as np


def detect_motion_peaks(
    video_path: str,
    sample_every_n_frames: int = 5,
    resize_width: int = 320,
    threshold_std: float = 1.2,
    progress_cb: Callable[[float], None] | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

    prev_gray = None
    times: list[float] = []
    mags: list[float] = []
    frame_idx = 0

    while True:
        ok, frame = cap.read()
        if not ok:
            break

        if frame_idx % sample_every_n_frames == 0:
            h, w = frame.shape[:2]
            scale = resize_width / float(w)
            small = cv2.resize(frame, (resize_width, int(h * scale)))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

            if prev_gray is not None:
                flow = cv2.calcOpticalFlowFarneback(
                    prev_gray, gray, None,
                    pyr_scale=0.5, levels=3, winsize=15,
                    iterations=3, poly_n=5, poly_sigma=1.2, flags=0,
                )
                mag, _ = cv2.cartToPolar(flow[..., 0], flow[..., 1])
                mags.append(float(mag.mean()))
                times.append(frame_idx / fps)

            prev_gray = gray

            if progress_cb and total_frames:
                progress_cb(min(1.0, frame_idx / total_frames))

        frame_idx += 1

    cap.release()

    times_arr = np.array(times, dtype=np.float64)
    mags_arr = np.array(mags, dtype=np.float64)

    if mags_arr.size == 0:
        return times_arr, mags_arr, times_arr

    score = (mags_arr - mags_arr.mean()) / (mags_arr.std() + 1e-9)
    peak_times = times_arr[score > threshold_std]
    return peak_times, score, times_arr
