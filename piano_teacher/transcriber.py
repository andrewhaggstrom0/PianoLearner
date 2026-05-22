"""basic-pitch wrapper: raw audio → list of note event dicts."""
from __future__ import annotations

from typing import Any

import numpy as np

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def midi_to_name(midi: int) -> str:
    """MIDI integer → scientific pitch (e.g. 60 → 'C4', 69 → 'A4')."""
    octave = (midi // 12) - 1
    pitch = NOTE_NAMES[midi % 12]
    return f"{pitch}{octave}"


def transcribe(audio: np.ndarray, samplerate: int = 22050) -> list[dict[str, Any]]:
    """Run basic-pitch on a mono float32 waveform; return note event dicts."""
    if audio.size == 0:
        return []

    # Lazy import — basic-pitch pulls in a large ML runtime.
    from basic_pitch.inference import predict
    from basic_pitch import ICASSP_2022_MODEL_PATH

    # basic-pitch's predict() accepts a file path or numpy array depending on
    # version; the audio-array form is provided via `audio_path_or_array`-like
    # kwargs in newer releases. Fall back to writing a temp wav for portability.
    import soundfile as sf
    import tempfile
    import os

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_path = tmp.name
    try:
        sf.write(tmp_path, audio, samplerate)
        model_output, midi_data, note_events = predict(
            tmp_path, model_or_model_path=ICASSP_2022_MODEL_PATH
        )
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    events: list[dict[str, Any]] = []
    for ev in note_events:
        # basic-pitch returns tuples: (start_s, end_s, pitch_midi, amplitude, pitch_bends)
        start_s, end_s, pitch_midi, amplitude = ev[0], ev[1], int(ev[2]), float(ev[3])
        events.append(
            {
                "start": round(start_s, 4),
                "end": round(end_s, 4),
                "midi": pitch_midi,
                "note": midi_to_name(pitch_midi),
                "velocity": max(1, min(127, round(amplitude * 127))),
            }
        )
    events.sort(key=lambda e: (e["start"], e["midi"]))
    return events
