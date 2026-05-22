# PianoTeacher

A desktop piano-learning app written in Python. Listen to your playing, transcribe
it (including chords) using Spotify's [basic-pitch](https://github.com/spotify/basic-pitch),
save sessions as JSON, render them as a musical score, and import printed sheet
music via [Audiveris](https://github.com/Audiveris/audiveris) OMR.

---

## Features

- **Composing tab** — Record from the microphone, transcribe to MIDI note events
  (polyphonic, chord-capable), store every detection as JSON, then render the
  transcript as a standard staff on demand. Chord labels (`C`, `Cm`, `C7`, etc.)
  are inferred from simultaneous notes via `music21.harmony`.
- **Scanning Sheet Music tab** — Pick a PDF or image of sheet music, run
  Audiveris OMR on it, load the produced MusicXML into `music21`, and display
  the engraved target score.
- **Playing Against Target tab** — Placeholder for the upcoming
  played-vs-expected comparison flow.

---

## Architecture

```
mic ──► Recorder (sounddevice)
        │
        ▼
     float32 buffer ──► transcriber.transcribe() ──► basic-pitch
                                                          │
                                                          ▼
                                              note events (start, end,
                                                          midi, velocity)
                                                          │
                                                          ▼
                                              store.save_session()
                                                          │
                                                          ▼
                                          sessions/session_<ts>.json
                                                          │
                                                          ▼
                                  notation.render() ──► music21 Score
                                                          │
                                                          ▼
                                              MusicXML → PNG (MuseScore)
                                                          │
                                                          ▼
                                              Tk display

PDF/PNG ──► omr.scan() ──► Audiveris CLI ──► MusicXML
                                                  │
                                                  ▼
                              music21.converter.parse()
                                                  │
                                                  ▼
                              notation.render_score() ──► PNG ──► Tk display
```

### Module map

| Module | Responsibility |
| --- | --- |
| `piano_teacher/app.py` | Tkinter UI. `ttk.Notebook` with three tabs; shared status bar; worker threads for I/O. |
| `piano_teacher/recorder.py` | `sounddevice.InputStream` capture at **22 050 Hz mono** (basic-pitch's native rate). Accumulates blocks in an in-memory list; `stop()` returns the full float32 waveform. |
| `piano_teacher/transcriber.py` | Wraps `basic_pitch.inference.predict()`. Writes a temporary WAV (via `soundfile`), runs the bundled ICASSP-2022 model, maps tuples to dicts `{start, end, midi, note, velocity}`. Includes `midi_to_name()`. |
| `piano_teacher/store.py` | JSON I/O: `save_session`, `load_session`, `latest_session`. Files land in `sessions/session_<ISO-ts>.json`. |
| `piano_teacher/notation.py` | Builds a `music21.stream.Score` from session JSON, groups events within 50 ms into `chord.Chord`s, quantizes durations to 16ths at 120 BPM, attaches chord labels as lyrics. `render_score()` is the reusable PNG/MusicXML writer shared with the OMR flow. |
| `piano_teacher/omr.py` | Locates the Audiveris executable (`AUDIVERIS` env var, `PATH`, common install dirs), runs it in `-batch -export` mode, returns the produced `.mxl`/`.xml` path. `load_score()` parses it with `music21`. |

### Pipeline guarantees

- **Detection is decoupled from notation.** Notes are persisted to JSON
  immediately on Stop; the score is only built when the user clicks
  **Generate Score**.
- **Polyphony.** `basic-pitch` is a polyphonic neural transcriber, so chords
  are detected as multiple events with near-identical `start` times. The 50 ms
  chord-grouping window lives in `notation.py:CHORD_WINDOW_S`.
- **Quantization.** Durations are quantized to the nearest 16th note at a
  fixed 120 BPM. Full rhythmic transcription is out of scope.

### Session JSON schema

```json
{
  "started_at": "2026-05-21T22:41:00+00:00",
  "stopped_at": "2026-05-21T22:41:14+00:00",
  "samplerate": 22050,
  "duration_s": 13.8,
  "events": [
    { "start": 1.23, "end": 1.61, "midi": 60, "note": "C4", "velocity": 92 },
    { "start": 1.24, "end": 1.61, "midi": 64, "note": "E4", "velocity": 88 },
    { "start": 1.25, "end": 1.61, "midi": 67, "note": "G4", "velocity": 90 }
  ]
}
```

---

## Dependencies

Python (declared in `requirements.txt`):

- `sounddevice` — mic capture (PortAudio)
- `numpy` — audio buffers
- `basic-pitch` — polyphonic ML transcription (CoreML on macOS arm64)
- `soundfile` — temp WAV writing for basic-pitch
- `music21` — score modeling, MusicXML I/O, chord-symbol inference
- `pillow` — PNG display in Tkinter

External tools (not installed by `pip`):

- **MuseScore 4** *(optional but recommended)* — needed for inline PNG score
  rendering. Without it, scores are written as `.musicxml` files the user
  opens externally. macOS: download from <https://musescore.org/> or
  `brew install --cask musescore`. Tell `music21` where it lives:
  ```bash
  python -c "from music21 import environment; us = environment.UserSettings(); \
    p = '/Applications/MuseScore 4.app/Contents/MacOS/mscore'; \
    us['musicxmlPath']=p; us['musescoreDirectPNGPath']=p"
  ```
- **Audiveris** *(required for the Scanning tab)* —
  <https://github.com/Audiveris/audiveris>. Requires **Java 17+**.
  PianoTeacher looks for it on `PATH`, in `/Applications`, or wherever
  `AUDIVERIS` env var points.

---

## Setup

```bash
cd "/path/to/PianoTeacher"
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Run:
```bash
python -m piano_teacher.app
```

---

## Layout

```
PianoTeacher/
├── README.md
├── requirements.txt
├── sessions/                       # JSON transcripts + rendered scores
│   └── rendered/
├── scans/                          # Audiveris outputs per source file
└── piano_teacher/
    ├── __init__.py
    ├── app.py
    ├── recorder.py
    ├── transcriber.py
    ├── store.py
    ├── notation.py
    └── omr.py
```

---

## Roadmap

- **Playing Against Target** — align played session JSON to the loaded target
  score and visualize correct / missed / wrong notes on the staff.
- Live follow-along cursor.
- Rhythm / tempo detection (drop the fixed-BPM assumption).
- Voice activation ("say start recording").
- Multi-page / multi-staff target score browsing.
