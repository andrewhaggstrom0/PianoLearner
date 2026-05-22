"""Optical Music Recognition via Audiveris CLI."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

CANDIDATE_PATHS = [
    "/Applications/Audiveris.app/Contents/MacOS/Audiveris",
    "/Applications/Audiveris/bin/Audiveris",
    str(Path.home() / "Applications/Audiveris.app/Contents/MacOS/Audiveris"),
]


def find_audiveris() -> Path | None:
    """Locate the Audiveris executable on PATH or common install dirs."""
    env = os.environ.get("AUDIVERIS")
    if env and Path(env).exists():
        return Path(env)
    found = shutil.which("audiveris") or shutil.which("Audiveris")
    if found:
        return Path(found)
    for p in CANDIDATE_PATHS:
        if Path(p).exists():
            return Path(p)
    return None


class AudiverisNotFound(RuntimeError):
    pass


def scan(input_path: Path | str, out_dir: Path | str) -> Path:
    """Run Audiveris on a PDF/image; return the path to the produced MusicXML."""
    input_path = Path(input_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    exe = find_audiveris()
    if exe is None:
        raise AudiverisNotFound(
            "Audiveris not found. Install from "
            "https://github.com/Audiveris/audiveris/releases (requires Java 17+), "
            "or set the AUDIVERIS env var to its executable path."
        )

    cmd = [
        str(exe),
        "-batch",
        "-export",
        "-output", str(out_dir),
        str(input_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Audiveris failed (exit {proc.returncode}):\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )

    # Find the produced .mxl or .xml — Audiveris writes <stem>/<stem>.mxl
    stem = input_path.stem
    candidates = [
        out_dir / stem / f"{stem}.mxl",
        out_dir / f"{stem}.mxl",
        out_dir / stem / f"{stem}.xml",
        out_dir / f"{stem}.xml",
    ]
    for c in candidates:
        if c.exists():
            return c
    # Fall back to a recursive glob.
    for ext in ("*.mxl", "*.xml", "*.musicxml"):
        hits = sorted(out_dir.rglob(ext))
        if hits:
            return hits[-1]
    raise FileNotFoundError(
        f"Audiveris finished but no MusicXML output was found under {out_dir}"
    )


def load_score(mxl_path: Path | str):
    """Parse a MusicXML/.mxl file into a music21 Score."""
    from music21 import converter
    return converter.parse(str(mxl_path))
