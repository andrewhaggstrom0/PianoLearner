"""Render a session JSON to a musical score via music21."""
from __future__ import annotations

from pathlib import Path
from typing import Any

CHORD_WINDOW_S = 0.05  # events within 50 ms are treated as a chord
TEMPO_BPM = 120
QUARTERS_PER_SECOND = TEMPO_BPM / 60.0
MIN_QL = 0.25  # 16th note


def _quantize(quarter_length: float) -> float:
    steps = max(1, round(quarter_length / MIN_QL))
    return steps * MIN_QL


def _group_chords(events: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    groups: list[list[dict[str, Any]]] = []
    for ev in events:
        if groups and abs(ev["start"] - groups[-1][0]["start"]) <= CHORD_WINDOW_S:
            groups[-1].append(ev)
        else:
            groups.append([ev])
    return groups


def chord_label(midis: list[int]) -> str | None:
    """Return a short chord label like 'C', 'Cm', 'C7' for a list of MIDI pitches.

    Returns None for single notes or unrecognized stacks.
    """
    if len(midis) < 2:
        return None
    from music21 import chord as m21chord, harmony

    c = m21chord.Chord(sorted(set(midis)))
    try:
        figure = harmony.chordSymbolFigureFromChord(c, includeChordType=False)
        if figure and figure != "Chord Symbol Cannot Be Identified":
            return figure
    except Exception:
        pass
    try:
        return c.pitchedCommonName
    except Exception:
        return None


def group_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group raw note events into chord/single-note groups with labels.

    Returns a list of {"start", "end", "notes":[ev...], "label": str|None}.
    """
    out: list[dict[str, Any]] = []
    for grp in _group_chords(sorted(events, key=lambda e: e["start"])):
        midis = [g["midi"] for g in grp]
        out.append(
            {
                "start": min(g["start"] for g in grp),
                "end": max(g["end"] for g in grp),
                "notes": grp,
                "label": chord_label(midis) if len(grp) > 1 else None,
            }
        )
    return out


def render(session: dict[str, Any], out_dir: Path | str) -> Path:
    """Render the session to an image (PNG) or MusicXML, return the path."""
    from music21 import stream, note, chord, tempo, meter

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    score = stream.Score()
    part = stream.Part()
    part.append(tempo.MetronomeMark(number=TEMPO_BPM))
    part.append(meter.TimeSignature("4/4"))

    grouped = group_events(session.get("events", []))

    prev_end = 0.0
    for group in grouped:
        start_s = group["start"]
        end_s = group["end"]

        # Optional rest if there's a gap before this group.
        gap_q = _quantize(max(0.0, (start_s - prev_end) * QUARTERS_PER_SECOND))
        if gap_q >= MIN_QL:
            part.append(note.Rest(quarterLength=gap_q))

        dur_q = max(MIN_QL, _quantize((end_s - start_s) * QUARTERS_PER_SECOND))
        notes = group["notes"]
        if len(notes) == 1:
            element = note.Note(notes[0]["midi"], quarterLength=dur_q)
        else:
            element = chord.Chord([n["midi"] for n in notes], quarterLength=dur_q)
        if group["label"]:
            element.lyric = group["label"]
        part.append(element)
        prev_end = end_s

    score.append(part)
    return render_score(score, out_dir, basename="score")


def render_score(score, out_dir: Path | str, basename: str = "score") -> Path:
    """Render any music21 Score to PNG (via MuseScore) or fall back to MusicXML."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    base = out_dir / basename
    try:
        fp = score.write("musicxml.png", fp=str(base))
        return Path(fp)
    except Exception:
        fp = score.write("musicxml", fp=str(base.with_suffix(".musicxml")))
        return Path(fp)
