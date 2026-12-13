"""Crisp HiDPI dark HUD GUI for Jarvis Voice Assistant (stdlib Tkinter, 0 extra deps)."""

from __future__ import annotations

import ctypes, math, queue, tkinter as tk
from typing import Callable

_COLORS = {
    "bg": "#090D16", "card": "#0F172A", "border": "#1E293B", "hover": "#334155",
    "fg": "#F8FAFC", "muted": "#94A3B8",
    "listening": "#38BDF8", "thinking": "#F59E0B", "working": "#A855F7",
    "speaking": "#22D3EE", "standby": "#64748B", "error": "#EF4444", "initializing": "#38BDF8",
}


def _enable_hidpi():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class JarvisHUD:
    def __init__(self, on_command: Callable[[str], None], on_toggle_sleep: Callable[[], None], on_close: Callable[[], None]):
        _enable_hidpi()
        self._on_command, self._on_toggle_sleep, self._on_close = on_command, on_toggle_sleep, on_close
        self._ui_q: queue.Queue = queue.Queue()
        self._state, self._detail, self._level, self._phase, self._pinned = "initializing", "Starting voice systems...", 0.0, 0.0, True

        self.root = tk.Tk()
        self.root.title("J.A.R.V.I.S.")
        self.root.geometry("420x580+40+40")
        self.root.minsize(360, 480)
        self.root.configure(bg=_COLORS["bg"])
        self.root.attributes("-topmost", True)
        self.root.protocol("WM_DELETE_WINDOW", self._handle_close)

        # Header
        hdr = tk.Frame(self.root, bg=_COLORS["card"], highlightbackground=_COLORS["border"], highlightthickness=1)
        hdr.pack(fill="x", padx=14, pady=(14, 6))
        tk.Label(hdr, text="J.A.R.V.I.S.", font=("Segoe UI", 12, "bold"), fg=_COLORS["fg"], bg=_COLORS["card"]).pack(side="left", padx=12, pady=10)
        self._badge = tk.Label(hdr, text="INIT", font=("Segoe UI", 8, "bold"), fg="#090D16", bg=_COLORS["listening"], padx=9, pady=3)
        self._badge.pack(side="left", padx=4)
        self._pin_btn = self._mk_btn(hdr, "Pinned", self._toggle_pin, _COLORS["border"])
        self._pin_btn.pack(side="right", padx=(4, 10), pady=8)
        self._sleep_btn = self._mk_btn(hdr, "Standby", self._on_toggle_sleep, _COLORS["border"])
        self._sleep_btn.pack(side="right", padx=2, pady=8)

        # Animated Arc-Reactor HUD Canvas
        self.canvas = tk.Canvas(self.root, width=392, height=188, bg=_COLORS["bg"], highlightthickness=0)
        self.canvas.pack(padx=14, pady=(4, 0))
        self._status_lbl = tk.Label(self.root, text=self._detail, font=("Segoe UI", 10), fg=_COLORS["muted"], bg=_COLORS["bg"], wraplength=380)
        self._status_lbl.pack(pady=(0, 8))

        # Bottom Input Bar (packed before feed so it is never clipped)
        bar = tk.Frame(self.root, bg=_COLORS["bg"])
        bar.pack(side="bottom", fill="x", padx=14, pady=(6, 14))
        self._entry = tk.Entry(bar, font=("Segoe UI", 10), bg=_COLORS["card"], fg=_COLORS["fg"], insertbackground=_COLORS["fg"], relief="flat", highlightbackground=_COLORS["border"], highlightthickness=1)
        self._entry.pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 8))
        self._entry.bind("<Return>", lambda _e: self._submit())
        self._mk_btn(bar, "Send", self._submit, _COLORS["listening"], fg="#090D16", bold=True, pad=(16, 7)).pack(side="right")

        # Scrollable Transcript Feed
        feed_frame = tk.Frame(self.root, bg=_COLORS["card"], highlightbackground=_COLORS["border"], highlightthickness=1)
        feed_frame.pack(fill="both", expand=True, padx=14, pady=4)
        self._feed = tk.Text(feed_frame, bg=_COLORS["card"], fg=_COLORS["fg"], font=("Segoe UI", 10), wrap="word", relief="flat", padx=12, pady=10, state="disabled", cursor="arrow")
        self._feed.pack(fill="both", expand=True)
        self._feed.tag_config("you", foreground="#93C5FD", font=("Segoe UI", 10, "bold"))
        self._feed.tag_config("jarvis", foreground="#22D3EE", font=("Segoe UI", 10, "bold"))
        self._feed.tag_config("sys", foreground=_COLORS["muted"], font=("Segoe UI", 9, "italic"))

    def _mk_btn(self, parent, text, cmd, bg, fg=_COLORS["fg"], bold=False, pad=(10, 4)):
        btn = tk.Button(parent, text=text, font=("Segoe UI", 9, "bold" if bold else "normal"), fg=fg, bg=bg, activebackground=_COLORS["hover"], activeforeground=_COLORS["fg"], relief="flat", cursor="hand2", padx=pad[0], pady=pad[1], command=cmd)
        if bg == _COLORS["border"]:
            btn.bind("<Enter>", lambda _e: btn.config(bg=_COLORS["hover"]))
            btn.bind("<Leave>", lambda _e: btn.config(bg=_COLORS["border"]))
        return btn

    def _toggle_pin(self):
        self._pinned = not self._pinned
        self.root.attributes("-topmost", self._pinned)
        self._pin_btn.config(text="Pinned" if self._pinned else "Unpinned")

    def _submit(self):
        if txt := self._entry.get().strip():
            self._entry.delete(0, "end")
            self._on_command(txt)

    def _handle_close(self):
        self._on_close()
        self.root.destroy()

    def set_state(self, state: str, detail: str = ""): self._ui_q.put(("state", state, detail))
    def set_level(self, rms: float): self._ui_q.put(("level", min(1.0, rms / 2200.0)))
    def log(self, speaker: str, text: str): self._ui_q.put(("log", speaker, text))
    def close(self): self._ui_q.put(("close",))

    def _draw_orb(self):
        c = self.canvas
        c.delete("all")
        cx, cy = 196, 94
        col = _COLORS.get(self._state, _COLORS["listening"])
        pulse = 3 * math.sin(self._phase) + (14 * self._level if self._state == "listening" else 0)
        if self._state == "speaking":
            pulse = 5 + 9 * abs(math.sin(self._phase * 2.2))

        # Outer HUD tick ring
        r_tick = 74 + pulse * 0.3
        for a in range(0, 360, 15):
            rad = math.radians(a + self._phase * (22 if self._state in ("thinking", "working") else 4))
            ln = 6 if a % 45 == 0 else 3
            c.create_line(cx + (r_tick - ln) * math.cos(rad), cy + (r_tick - ln) * math.sin(rad), cx + r_tick * math.cos(rad), cy + r_tick * math.sin(rad), fill=_COLORS["border"] if a % 45 else col, width=2 if a % 45 == 0 else 1)

        # Rotating arc segments
        deg = (self._phase * (110 if self._state in ("thinking", "working") else 35)) % 360
        r_arc = 58 + pulse * 0.45
        for start in (deg, deg + 120, deg + 240):
            c.create_arc(cx - r_arc, cy - r_arc, cx + r_arc, cy + r_arc, start=start, extent=75, style="arc", outline=col, width=3)

        # Inner core + reactive voice bars
        c.create_oval(cx - 42, cy - 42, cx + 42, cy + 42, outline=_COLORS["border"], width=1)
        c.create_oval(cx - 31, cy - 31, cx + 31, cy + 31, fill=_COLORS["card"], outline=col, width=2)
        for i, offset in enumerate((-16, -8, 0, 8, 16)):
            amp = 3 if self._state == "standby" else (
                8 + 15 * abs(math.sin(self._phase * 2.5 + i)) if self._state == "speaking"
                else 5 + 16 * self._level * (1.0 - abs(i - 2) * 0.2) if self._state == "listening"
                else 6 + 6 * abs(math.sin(self._phase * 1.8 + i))
            )
            c.create_line(cx + offset, cy - amp, cx + offset, cy + amp, fill=col, width=3, capstyle="round")

    def _tick(self):
        while not self._ui_q.empty():
            msg = self._ui_q.get_nowait()
            kind = msg[0]
            if kind == "state":
                self._state, self._detail = msg[1], msg[2]
                col = _COLORS.get(self._state, _COLORS["listening"])
                self._badge.config(text=self._state.upper(), bg=col)
                self._status_lbl.config(text=self._detail or self._state.capitalize())
                self._sleep_btn.config(text="Wake" if self._state == "standby" else "Standby")
            elif kind == "level":
                self._level = msg[1]
            elif kind == "log":
                _, spk, txt = msg
                tag = "you" if spk.lower() == "you" else ("jarvis" if spk.lower() == "jarvis" else "sys")
                self._feed.config(state="normal"); self._feed.insert("end", f"{spk}: ", tag); self._feed.insert("end", f"{txt}\n\n"); self._feed.see("end"); self._feed.config(state="disabled")
            elif kind == "close":
                self.root.destroy(); return
        self._phase += 0.22
        self._draw_orb()
        self.root.after(45, self._tick)

    def run(self):
        self.root.after(45, self._tick)
        self.root.mainloop()
