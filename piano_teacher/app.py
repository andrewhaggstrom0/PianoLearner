"""Tkinter GUI for PianoTeacher — three tabs: Composing, Scanning, Playing."""
from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox, filedialog

from . import store, omr
from .notation import render, render_score, group_events
from .recorder import Recorder, SAMPLE_RATE
from .transcriber import transcribe

ROOT_DIR = Path(__file__).resolve().parent.parent
SESSIONS_DIR = ROOT_DIR / "sessions"
SCANS_DIR = ROOT_DIR / "scans"


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("PianoTeacher")
        self.root.geometry("1000x780")

        self.recorder = Recorder(samplerate=SAMPLE_RATE)
        self.last_session_path: Path | None = store.latest_session()
        self.target_score_image: Path | None = None
        self._photo_played = None  # keep refs so PhotoImage isn't GC'd
        self._photo_target = None

        self.status = tk.StringVar(value="Idle.")

        self._build_ui()
        self._refresh_compose_buttons(recording=False, busy=False)

    # ---------- layout ----------

    def _build_ui(self) -> None:
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=10, pady=(10, 0))

        self.tab_compose = ttk.Frame(notebook)
        self.tab_scan = ttk.Frame(notebook)
        self.tab_play = ttk.Frame(notebook)
        notebook.add(self.tab_compose, text="Composing")
        notebook.add(self.tab_scan, text="Scanning Sheet Music")
        notebook.add(self.tab_play, text="Playing Against Target")

        self._build_compose_tab(self.tab_compose)
        self._build_scan_tab(self.tab_scan)
        self._build_play_tab(self.tab_play)

        ttk.Label(self.root, textvariable=self.status, anchor="w").pack(
            fill="x", padx=10, pady=(4, 8)
        )

    def _build_compose_tab(self, parent: ttk.Frame) -> None:
        top = ttk.Frame(parent, padding=10)
        top.pack(fill="x")

        self.start_btn = ttk.Button(top, text="Start Recording", command=self.on_start)
        self.start_btn.pack(side="left", padx=4)
        self.stop_btn = ttk.Button(top, text="Stop", command=self.on_stop)
        self.stop_btn.pack(side="left", padx=4)
        self.score_btn = ttk.Button(top, text="Generate Score", command=self.on_generate)
        self.score_btn.pack(side="left", padx=4)

        body = ttk.PanedWindow(parent, orient="horizontal")
        body.pack(fill="both", expand=True, padx=10, pady=10)

        left = ttk.Frame(body)
        ttk.Label(left, text="Detected notes").pack(anchor="w")
        self.note_list = tk.Listbox(left, width=34)
        self.note_list.pack(fill="both", expand=True)
        body.add(left, weight=1)

        right = ttk.Frame(body)
        ttk.Label(right, text="Score (your playing)").pack(anchor="w")
        self.played_score_label = ttk.Label(right, text="(no score yet)", anchor="center")
        self.played_score_label.pack(fill="both", expand=True)
        body.add(right, weight=3)

    def _build_scan_tab(self, parent: ttk.Frame) -> None:
        top = ttk.Frame(parent, padding=10)
        top.pack(fill="x")

        self.scan_btn = ttk.Button(top, text="Scan Sheet Music…", command=self.on_scan)
        self.scan_btn.pack(side="left", padx=4)
        ttk.Label(
            top,
            text="Pick a PDF or image of sheet music. Requires Audiveris installed.",
        ).pack(side="left", padx=8)

        body = ttk.Frame(parent, padding=10)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Target score").pack(anchor="w")
        self.target_score_label = ttk.Label(
            body,
            text="(no target loaded — click 'Scan Sheet Music…')",
            anchor="center",
        )
        self.target_score_label.pack(fill="both", expand=True)

    def _build_play_tab(self, parent: ttk.Frame) -> None:
        msg = (
            "Coming soon.\n\n"
            "This tab will let you record yourself playing the scanned target piece\n"
            "and show which notes were correct, missed, or wrong.\n\n"
            "First, scan a piece in the 'Scanning Sheet Music' tab."
        )
        ttk.Label(parent, text=msg, padding=40, justify="center").pack(
            expand=True, fill="both"
        )

    # ---------- button state ----------

    def _refresh_compose_buttons(self, *, recording: bool, busy: bool) -> None:
        self.start_btn.state(["disabled"] if recording or busy else ["!disabled"])
        self.stop_btn.state(["!disabled"] if recording and not busy else ["disabled"])
        can_score = (not recording) and (not busy) and (self.last_session_path is not None)
        self.score_btn.state(["!disabled"] if can_score else ["disabled"])

    # ---------- Composing tab handlers ----------

    def on_start(self) -> None:
        try:
            self.recorder.start()
        except Exception as e:
            messagebox.showerror("Recorder error", str(e))
            return
        self.note_list.delete(0, tk.END)
        self.status.set("Listening…")
        self._refresh_compose_buttons(recording=True, busy=False)

    def on_stop(self) -> None:
        self.status.set("Stopping…")
        self._refresh_compose_buttons(recording=True, busy=True)
        threading.Thread(target=self._stop_worker, daemon=True).start()

    def _stop_worker(self) -> None:
        try:
            audio = self.recorder.stop()
            duration = len(audio) / SAMPLE_RATE if audio.size else 0.0
            self.root.after(0, lambda: self.status.set(
                f"Transcribing {duration:.1f}s of audio…"
            ))
            events = transcribe(audio, samplerate=SAMPLE_RATE)
            path = store.save_session(
                events,
                started_at=self.recorder.started_at,
                stopped_at=self.recorder.stopped_at,
                samplerate=SAMPLE_RATE,
                duration_s=duration,
            )
            self.last_session_path = path
            self.root.after(0, lambda: self._populate_notes(events, path))
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Transcription error", str(e)))
            self.root.after(0, lambda: self.status.set("Error."))
            self.root.after(0, lambda: self._refresh_compose_buttons(recording=False, busy=False))

    def _populate_notes(self, events: list, path: Path) -> None:
        self.note_list.delete(0, tk.END)
        for grp in group_events(events):
            notes = grp["notes"]
            if len(notes) == 1:
                ev = notes[0]
                self.note_list.insert(
                    tk.END,
                    f"{ev['start']:6.2f}s  {ev['note']:<4} (MIDI {ev['midi']}, vel {ev['velocity']})",
                )
            else:
                names = " ".join(n["note"] for n in notes)
                label = grp["label"] or "chord"
                self.note_list.insert(tk.END, f"{grp['start']:6.2f}s  [{label}]  {names}")
        self.status.set(f"Saved {path.name} ({len(events)} events).")
        self._refresh_compose_buttons(recording=False, busy=False)

    def on_generate(self) -> None:
        if self.last_session_path is None:
            messagebox.showinfo("No session", "Record something first.")
            return
        self.status.set("Generating score…")
        self._refresh_compose_buttons(recording=False, busy=True)
        threading.Thread(target=self._generate_worker, daemon=True).start()

    def _generate_worker(self) -> None:
        try:
            session = store.load_session(self.last_session_path)
            out_dir = SESSIONS_DIR / "rendered"
            path = render(session, out_dir)
            self.root.after(0, lambda: self._show_played_score(path))
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Render error", str(e)))
            self.root.after(0, lambda: self.status.set("Error."))
            self.root.after(0, lambda: self._refresh_compose_buttons(recording=False, busy=False))

    def _show_played_score(self, path: Path) -> None:
        self._photo_played = self._display_image(self.played_score_label, path, "played")
        self.status.set(f"Score ready: {path.name}")
        self._refresh_compose_buttons(recording=False, busy=False)

    # ---------- Scanning tab handlers ----------

    def on_scan(self) -> None:
        if omr.find_audiveris() is None:
            messagebox.showerror(
                "Audiveris not found",
                "Install Audiveris from\n"
                "https://github.com/Audiveris/audiveris/releases\n"
                "(requires Java 17+), or set the AUDIVERIS env var.",
            )
            return
        file_path = filedialog.askopenfilename(
            title="Choose sheet music",
            filetypes=[
                ("Sheet music", "*.pdf *.png *.jpg *.jpeg *.tif *.tiff"),
                ("All files", "*.*"),
            ],
        )
        if not file_path:
            return
        self.scan_btn.state(["disabled"])
        self.status.set(f"Scanning {Path(file_path).name} with Audiveris…")
        threading.Thread(target=self._scan_worker, args=(Path(file_path),), daemon=True).start()

    def _scan_worker(self, input_path: Path) -> None:
        try:
            out_dir = SCANS_DIR / input_path.stem
            mxl_path = omr.scan(input_path, out_dir)
            self.root.after(0, lambda: self.status.set(
                f"Rendering target from {mxl_path.name}…"
            ))
            score = omr.load_score(mxl_path)
            image_path = render_score(score, out_dir, basename=f"{input_path.stem}_target")
            self.target_score_image = image_path
            self.root.after(0, lambda: self._show_target_score(image_path))
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Scan error", str(e)))
            self.root.after(0, lambda: self.status.set("Scan failed."))
            self.root.after(0, lambda: self.scan_btn.state(["!disabled"]))

    def _show_target_score(self, path: Path) -> None:
        self._photo_target = self._display_image(self.target_score_label, path, "target")
        self.status.set(f"Target loaded: {path.name}")
        self.scan_btn.state(["!disabled"])

    # ---------- shared image display ----------

    def _display_image(self, label: ttk.Label, path: Path, kind: str):
        if path.suffix.lower() == ".png":
            try:
                from PIL import Image, ImageTk
                img = Image.open(path)
                img.thumbnail((900, 600))
                photo = ImageTk.PhotoImage(img)
                label.configure(image=photo, text="")
                return photo
            except Exception as e:
                label.configure(image="", text=f"Could not display image: {e}")
                return None
        label.configure(
            image="",
            text=f"{kind.title()} score written to:\n{path}\n\n"
                 "Install MuseScore 4 for inline PNG rendering.",
        )
        return None


def main() -> None:
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
