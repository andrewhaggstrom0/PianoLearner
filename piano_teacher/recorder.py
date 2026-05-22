"""Microphone capture into an in-memory buffer."""
from __future__ import annotations

import threading
from datetime import datetime, timezone

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 22050  # basic-pitch's native rate
CHANNELS = 1
BLOCKSIZE = 1024


class Recorder:
    def __init__(self, samplerate: int = SAMPLE_RATE):
        self.samplerate = samplerate
        self._blocks: list[np.ndarray] = []
        self._stream: sd.InputStream | None = None
        self._lock = threading.Lock()
        self.started_at: str | None = None
        self.stopped_at: str | None = None

    def _callback(self, indata, frames, time_info, status):  # noqa: ARG002
        with self._lock:
            self._blocks.append(indata.copy().reshape(-1))

    def start(self) -> None:
        if self._stream is not None:
            raise RuntimeError("Recorder already running")
        self._blocks = []
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.stopped_at = None
        self._stream = sd.InputStream(
            samplerate=self.samplerate,
            channels=CHANNELS,
            blocksize=BLOCKSIZE,
            dtype="float32",
            callback=self._callback,
        )
        self._stream.start()

    def stop(self) -> np.ndarray:
        if self._stream is None:
            raise RuntimeError("Recorder is not running")
        self._stream.stop()
        self._stream.close()
        self._stream = None
        self.stopped_at = datetime.now(timezone.utc).isoformat()
        with self._lock:
            if not self._blocks:
                return np.zeros(0, dtype=np.float32)
            return np.concatenate(self._blocks).astype(np.float32)
