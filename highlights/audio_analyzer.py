from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import librosa
import numpy as np


def _extract_audio_to_wav(video_path: str, sample_rate: int = 16000) -> str:
    out = Path(tempfile.gettempdir()) / f"hl_audio_{Path(video_path).stem}.wav"
    cmd = [
        "ffmpeg", "-y", "-i", video_path,
        "-vn", "-ac", "1", "-ar", str(sample_rate),
        "-f", "wav", str(out),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return str(out)


def detect_audio_peaks(
    video_path: str,
    threshold_std: float = 1.5,
    frame_length: int = 2048,
    hop_length: int = 512,
    sample_rate: int = 16000,
) -> tuple[np.ndarray, np.ndarray, float]:
    # 16 kHz mono is ample for crowd-noise energy and keeps the in-memory
    # audio array small enough for long (whole-match) videos.
    wav_path = _extract_audio_to_wav(video_path, sample_rate)
    y, sr = librosa.load(wav_path, sr=sample_rate, mono=True)

    rms = librosa.feature.rms(y=y, frame_length=frame_length, hop_length=hop_length)[0]
    db = librosa.amplitude_to_db(rms, ref=np.max)

    times = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=hop_length)
    score = (db - db.mean()) / (db.std() + 1e-9)

    peak_mask = score > threshold_std
    peak_times = times[peak_mask]

    duration = float(librosa.get_duration(y=y, sr=sr))
    return peak_times, score, duration
