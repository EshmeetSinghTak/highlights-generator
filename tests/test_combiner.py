"""Unit tests for the signal-fusion logic in highlights.combiner.

`combine_signals` is the heart of the app: it turns two lists of peak
timestamps (audio + motion) into the final highlight segments. It's pure,
deterministic, and ffmpeg-free, so it's the natural thing to test in isolation.

Run with:  pytest -q
"""
from __future__ import annotations

import numpy as np
import pytest

from highlights.combiner import combine_signals


def _audio(*times: float) -> np.ndarray:
    return np.array(times, dtype=np.float64)


def test_no_peaks_yields_no_segments():
    segs = combine_signals(_audio(), _audio(), duration=20.0)
    assert segs == []


def test_single_audio_peak_produces_one_padded_segment():
    # One peak at t=10s, audio-only weighting, 2s/3s padding.
    segs = combine_signals(
        audio_peak_times=_audio(10.0),
        motion_peak_times=_audio(),
        duration=20.0,
        audio_weight=1.0,
        motion_weight=0.0,
        score_threshold=0.4,
        pad_before=2.0,
        pad_after=3.0,
        min_segment_len=2.0,
    )
    # bin 10 is "above"; start = 10-2 = 8, end = (10+1)+3 = 14.
    assert segs == [(8.0, 14.0)]


def test_below_threshold_signal_is_ignored():
    # A peak contributes weight 0.3, threshold is 0.4 -> nothing fires.
    segs = combine_signals(
        audio_peak_times=_audio(10.0),
        motion_peak_times=_audio(),
        duration=20.0,
        audio_weight=0.3,
        motion_weight=0.7,
        score_threshold=0.4,
    )
    assert segs == []


def test_motion_only_is_symmetric_to_audio():
    audio_segs = combine_signals(
        _audio(10.0), _audio(), duration=20.0,
        audio_weight=1.0, motion_weight=0.0,
        pad_before=2.0, pad_after=3.0,
    )
    motion_segs = combine_signals(
        _audio(), _audio(10.0), duration=20.0,
        audio_weight=0.0, motion_weight=1.0,
        pad_before=2.0, pad_after=3.0,
    )
    assert audio_segs == motion_segs


def test_nearby_segments_merge_within_gap():
    # Two peaks at 5s and 8s, no padding. Raw segments (5,6) and (8,9);
    # the 2s gap <= merge_gap=3 so they collapse into one.
    segs = combine_signals(
        audio_peak_times=_audio(5.0, 8.0),
        motion_peak_times=_audio(),
        duration=20.0,
        audio_weight=1.0,
        motion_weight=0.0,
        pad_before=0.0,
        pad_after=0.0,
        merge_gap=3.0,
        min_segment_len=0.5,
    )
    assert segs == [(5.0, 9.0)]


def test_distant_segments_do_not_merge():
    segs = combine_signals(
        audio_peak_times=_audio(5.0, 15.0),
        motion_peak_times=_audio(),
        duration=20.0,
        audio_weight=1.0,
        motion_weight=0.0,
        pad_before=0.0,
        pad_after=0.0,
        merge_gap=3.0,
        min_segment_len=0.5,
    )
    assert segs == [(5.0, 6.0), (15.0, 16.0)]


def test_short_segments_filtered_by_min_length():
    # Single bin with no padding -> 1s segment, below the 2s minimum.
    segs = combine_signals(
        audio_peak_times=_audio(5.0),
        motion_peak_times=_audio(),
        duration=20.0,
        audio_weight=1.0,
        motion_weight=0.0,
        pad_before=0.0,
        pad_after=0.0,
        min_segment_len=2.0,
    )
    assert segs == []


def test_padding_clamps_to_video_bounds():
    # Peak at the very start and very end with large padding must not produce
    # negative starts or ends beyond the duration.
    segs = combine_signals(
        audio_peak_times=_audio(0.0, 19.0),
        motion_peak_times=_audio(),
        duration=20.0,
        audio_weight=1.0,
        motion_weight=0.0,
        pad_before=5.0,
        pad_after=5.0,
        merge_gap=0.0,
        min_segment_len=0.5,
    )
    assert segs[0][0] == 0.0           # start clamped to 0
    assert segs[-1][1] == 20.0         # end clamped to duration
    for start, end in segs:
        assert 0.0 <= start < end <= 20.0


def test_weights_blend_audio_and_motion():
    # Neither signal alone clears 0.6, but together (0.5+0.5) they do.
    segs = combine_signals(
        audio_peak_times=_audio(10.0),
        motion_peak_times=_audio(10.0),
        duration=20.0,
        audio_weight=0.5,
        motion_weight=0.5,
        score_threshold=0.6,
        pad_before=0.0,
        pad_after=0.0,
        min_segment_len=0.5,
    )
    assert segs == [(10.0, 11.0)]


@pytest.mark.parametrize("duration", [1.0, 5.0, 60.0, 600.0])
def test_runs_across_a_range_of_durations(duration):
    # Smoke test: no crashes and every segment stays in-bounds and ordered.
    rng_times = _audio(*[t for t in (0.5, duration / 2, duration - 0.5) if t >= 0])
    segs = combine_signals(rng_times, rng_times, duration=duration)
    for start, end in segs:
        assert 0.0 <= start < end <= duration
