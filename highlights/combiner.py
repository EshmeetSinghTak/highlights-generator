from __future__ import annotations

import numpy as np


def _to_density(times: np.ndarray, duration: float, bin_size: float) -> np.ndarray:
    n_bins = max(1, int(np.ceil(duration / bin_size)))
    grid = np.zeros(n_bins, dtype=np.float64)
    if times.size == 0:
        return grid
    idx = np.clip((times / bin_size).astype(int), 0, n_bins - 1)
    np.add.at(grid, idx, 1.0)
    return grid


def _normalize(x: np.ndarray) -> np.ndarray:
    if x.size == 0 or x.max() == 0:
        return x
    return x / x.max()


def combine_signals(
    audio_peak_times: np.ndarray,
    motion_peak_times: np.ndarray,
    duration: float,
    bin_size: float = 1.0,
    audio_weight: float = 0.5,
    motion_weight: float = 0.5,
    score_threshold: float = 0.4,
    pad_before: float = 2.0,
    pad_after: float = 3.0,
    merge_gap: float = 1.5,
    min_segment_len: float = 2.0,
) -> list[tuple[float, float]]:
    audio_density = _normalize(_to_density(audio_peak_times, duration, bin_size))
    motion_density = _normalize(_to_density(motion_peak_times, duration, bin_size))

    n = max(audio_density.size, motion_density.size)
    audio_density = np.pad(audio_density, (0, n - audio_density.size))
    motion_density = np.pad(motion_density, (0, n - motion_density.size))

    combined = audio_weight * audio_density + motion_weight * motion_density
    above = combined >= score_threshold

    segments: list[tuple[float, float]] = []
    i = 0
    while i < n:
        if above[i]:
            j = i
            while j < n and above[j]:
                j += 1
            start = max(0.0, i * bin_size - pad_before)
            end = min(duration, j * bin_size + pad_after)
            segments.append((start, end))
            i = j
        else:
            i += 1

    if not segments:
        return segments

    merged: list[tuple[float, float]] = [segments[0]]
    for s, e in segments[1:]:
        ps, pe = merged[-1]
        if s - pe <= merge_gap:
            merged[-1] = (ps, max(pe, e))
        else:
            merged.append((s, e))

    return [(s, e) for (s, e) in merged if (e - s) >= min_segment_len]
