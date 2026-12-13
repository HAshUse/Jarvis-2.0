"""OpenJarvis Hands-free Voice & Hotkey Dual Activator (Fast + Iron-Man Actions)."""

from __future__ import annotations

import base64, ctypes, datetime, html, io, json, logging, os, queue, re, shutil, struct, subprocess, sys, threading, time, urllib.parse, warnings, wave, webbrowser, winreg
from ctypes import wintypes
from typing import Optional

import httpx

warnings.filterwarnings("ignore")
logging.getLogger("huggingface_hub").setLevel(logging.ERROR)
os.environ.pop("CURL_CA_BUNDLE", None)
os.environ.update({"HF_HUB_DISABLE_SYMLINKS_WARNING": "1", "HF_HUB_VERBOSITY": "error", "HF_HUB_OFFLINE": "1"})
_env = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
if os.path.exists(_env):
    with open(_env, encoding="utf-8") as _f:
        for _line in _f:
            if "=" in _line and not _line.lstrip().startswith("#"):
                _k, _v = _line.strip().split("=", 1)
                os.environ.setdefault(_k.strip(), _v.strip().strip("\"'"))

from rich.console import Console
from rich.panel import Panel

console = Console()
WAKE_PATTERNS = [re.compile(p) for p in (r"\bhey jarvis\b", r"\bhi jarvis\b", r"\bok jarvis\b", r"\bhello jarvis\b", r"^\s*jarvis\b")]
SAMPLE_RATE, CHUNK, SILENCE_THRESHOLD = 16000, 1024, 600
_LAST_URL = ""
_EXIT_RE = re.compile(r"^(?:(?:ok|okay|please|hey)[,\s]+)?(?:(?:jarvis|darvis)[,\s]+)?(?:exit|quit|power\s*off|shut\s*down|good\s*bye)(?:[,\s]+(?:jarvis|darvis))?$")
_SLEEP_RE = re.compile(r"^(?:(?:ok|okay|please|hey)[,\s]+)?(?:(?:jarvis|darvis)[,\s]+)?(?:sleep|go to sleep|stand\s*by|take a rest|suspend)(?:[,\s]+(?:jarvis|darvis))?$")

_APPS = {
    "chrome": "chrome", "browser": "https://www.google.com", "google": "https://www.google.com",
    "youtube": "https://www.youtube.com", "you to": "https://www.youtube.com", "your doom": "https://www.youtube.com",
    "your tube": "https://www.youtube.com", "u tube": "https://www.youtube.com",
    "github": "https://github.com", "gmail": "https://mail.google.com", "chatgpt": "https://chatgpt.com",
    "reddit": "https://www.reddit.com", "linkedin": "https://www.linkedin.com", "netflix": "https://www.netflix.com",
    "wikipedia": "https://www.wikipedia.org", "amazon": "https://www.amazon.com", "instagram": "https://www.instagram.com",
    "notepad": "notepad", "notes": "notepad", "calculator": "calc", "calc": "calc", "terminal": "wt",
    "powershell": "powershell", "cmd": "cmd", "explorer": "explorer", "files": "explorer",
    "vs code": "code", "vscode": "code", "code": "code", "settings": "ms-settings:",
    "whatsapp": "whatsapp:", "whatsapp web": "https://web.whatsapp.com",
    "drive": "https://drive.google.com", "google drive": "https://drive.google.com",
    "docs": "https://docs.google.com", "sheets": "https://sheets.google.com",
}
_MEDIA_KEYS = {
    "volume up": 0xAF, "louder": 0xAF, "increase volume": 0xAF,
    "volume down": 0xAE, "quieter": 0xAE, "decrease volume": 0xAE,
    "mute": 0xAD, "unmute": 0xAD,
    "pause": 0xB3, "play": 0xB3, "resume": 0xB3, "stop music": 0xB2, "stop playing": 0xB2,
    "next track": 0xB0, "next song": 0xB0, "next video": 0xB0, "skip": 0xB0, "skip song": 0xB0, "next": 0xB0,
    "previous track": 0xB1, "previous song": 0xB1, "previous video": 0xB1,
}
_BROWSER_KEYS = {
    "new tab": (0x54, 0x11), "open a new tab": (0x54, 0x11), "close tab": (0x57, 0x11),
    "close this tab": (0x57, 0x11), "close the tab": (0x57, 0x11),
    "refresh page": (0x74, None), "scroll down": (0x22, None), "scroll up": (0x21, None),
}


def _rms(data: bytes) -> float:
    n = len(data) // 2
    return 0.0 if n == 0 else (sum(s * s for s in struct.unpack(f"{n}h", data[: n * 2])) / n) ** 0.5


def _frames_to_wav(frames: list[bytes]) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(SAMPLE_RATE); wf.writeframes(b"".join(frames))
    return buf.getvalue()


def _calibrate_noise_floor(samples: int = 16) -> float:
    import sounddevice as sd
    try:
        with sd.RawInputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=CHUNK) as s:
            vals = [_rms(bytes(s.read(CHUNK)[0])) for _ in range(samples)]
        # Gate just above ambient room noise; Silero VAD filters non-speech
        return max(500.0, min(1200.0, sorted(vals)[len(vals) // 2] * 2.0 + 150.0))
    except Exception:
        return float(SILENCE_THRESHOLD)


def record_until_silence(
    abort_event: Optional[threading.Event] = None,
    silence_seconds: float = 1.1,
    startup_silence_seconds: float = 12.0,
    max_seconds: float = 15.0,
    threshold: float = SILENCE_THRESHOLD,
    min_speech_chunks: int = 3,
    level_cb=None,
) -> tuple[bytes, bool]:
    import sounddevice as sd
    silence_limit, startup_limit = int(silence_seconds * SAMPLE_RATE / CHUNK), max(1, int(startup_silence_seconds * SAMPLE_RATE / CHUNK))
    frames, silence_count, speech_chunks = [], 0, 0
    try:
        with sd.RawInputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=CHUNK) as stream:
            for _ in range(int(max_seconds * SAMPLE_RATE / CHUNK)):
                if abort_event and abort_event.is_set():
                    return b"", True
                data = bytes(stream.read(CHUNK)[0])
                frames.append(data)
                level = _rms(data)
                if level_cb:
                    level_cb(level)
                if level > threshold:
                    speech_chunks += 1; silence_count = 0
                elif speech_chunks == 0 and len(frames) >= startup_limit:
                    break
                elif speech_chunks > 0:
                    silence_count += 1
                    if silence_count >= silence_limit:
                        break
    except Exception as e:
        console.print(f"[dim red]Audio error: {e}[/dim red]")
        return b"", False
    return (_frames_to_wav(frames), False) if (frames and speech_chunks >= min_speech_chunks) else (b"", False)


class Win32GlobalHotkeyListener(threading.Thread):
    def __init__(self, on_hotkey):
        super().__init__(daemon=True)
        self.on_hotkey, self.running, self.ready = on_hotkey, False, threading.Event()

    def run(self):
        u32 = ctypes.windll.user32
        self.thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        ok1 = u32.RegisterHotKey(None, 101, 0x0002 | 0x4000, 0x4A)
        ok2 = u32.RegisterHotKey(None, 102, 0x0002 | 0x0004 | 0x4000, 0x4A)
        self.ready.set(); self.running = True
        msg = wintypes.MSG()
        while self.running and u32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == 0x0312:
                self.on_hotkey()
            elif msg.message == 0x0012:
                break
        if ok1: u32.UnregisterHotKey(None, 101)
        if ok2: u32.UnregisterHotKey(None, 102)

    def stop(self):
        self.running = False
        if getattr(self, "thread_id", None):
            ctypes.windll.user32.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)


def matches_wake_word(text: str) -> tuple[bool, str]:
    cleaned = text.lower().strip()
    for pat in WAKE_PATTERNS:
        m = pat.search(cleaned)
        if m:
            return True, cleaned[m.end():].strip(" ,.:;!?")
    return False, ""


def _system_status() -> str:
    class MEM(ctypes.Structure):
        _fields_ = [("len", wintypes.DWORD), ("load", wintypes.DWORD), ("tp", ctypes.c_uint64), ("ap", ctypes.c_uint64), ("tf", ctypes.c_uint64), ("af", ctypes.c_uint64), ("tv", ctypes.c_uint64), ("av", ctypes.c_uint64), ("ev", ctypes.c_uint64)]
    class PWR(ctypes.Structure):
        _fields_ = [("ac", ctypes.c_byte), ("flag", ctypes.c_byte), ("pct", ctypes.c_byte), ("res", ctypes.c_byte), ("life", wintypes.DWORD), ("full", wintypes.DWORD)]
    mem, pwr = MEM(len=ctypes.sizeof(MEM)), PWR()
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))
    ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(pwr))
    free_gb = shutil.disk_usage("C:\\").free // (1024 ** 3)
    bat = f", battery at {pwr.pct}%" if 0 <= pwr.pct <= 100 else ""
    return f"All systems nominal, sir. Memory is at {mem.load}%{bat}, and {free_gb} gigabytes free on drive C."


def _find_windows_app(name: str) -> Optional[str]:
    t = name.lower().strip()
    if len(t) < 2:
        return None
    fallback = None
    for root in (os.environ.get("APPDATA", ""), os.environ.get("ProgramData", "")):
        menu = os.path.join(root, "Microsoft", "Windows", "Start Menu", "Programs")
        if os.path.isdir(menu):
            for dp, _, files in os.walk(menu):
                for f in files:
                    if f.lower().endswith(".lnk"):
                        stem = f[:-4].lower()
                        if stem == t:
                            return os.path.join(dp, f)
                        if not fallback and re.search(rf"\b{re.escape(t)}\b", stem):
                            fallback = os.path.join(dp, f)
    if fallback:
        return fallback
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for sub in (f"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\{t}.exe", f"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\{t}"):
            try:
                with winreg.OpenKey(hive, sub) as k:
                    val, _ = winreg.QueryValueEx(k, "")
                    if val and os.path.exists(val.strip('"')):
                        return val.strip('"')
            except OSError:
                pass
    return None


def _open_target(target: str) -> str:
    global _LAST_URL
    t = re.sub(r"^(?:the|website|app)\b\s*", "", target.lower().strip(" .!?,"))
    is_site = t.endswith((" website", " site"))
    t = re.sub(r"\s+(?:website|site|app)$", "", t).strip()
    if len(t) < 2:
        return "Please tell me what to open, sir."
    dest = _APPS.get(t)
    if dest:
        if dest.startswith("http"):
            _LAST_URL = dest; webbrowser.open(dest)
        elif dest.endswith(":"):
            os.startfile(dest)
        else:
            subprocess.Popen(dest, shell=True)
        return f"Opening {t}, sir."
    if "." in t and " " not in t:
        _LAST_URL = t if t.startswith("http") else f"https://{t}"
        webbrowser.open(_LAST_URL)
        return f"Opening {t}, sir."
    exe = shutil.which(t) or _find_windows_app(t)
    if exe:
        os.startfile(exe) if exe.lower().endswith(".lnk") else subprocess.Popen([exe])
        return f"Opening {t}, sir."
    if os.path.exists(target.strip(" \"'")):
        os.startfile(target.strip(" \"'"))
        return f"Opening {t}, sir."
    if is_site and " " not in t:
        _LAST_URL = f"https://www.{t}.com"
        webbrowser.open(_LAST_URL)
        return f"Opening {t}.com, sir."
    return f"I could not find {t} on this system, sir."


def _press_key(vk: int, mod: Optional[int] = None) -> None:
    u32 = ctypes.windll.user32
    if mod: u32.keybd_event(mod, 0, 0, 0)
    u32.keybd_event(vk, 0, 0, 0); u32.keybd_event(vk, 0, 2, 0)
    if mod: u32.keybd_event(mod, 0, 2, 0)


def _paste_text(text: str) -> None:
    subprocess.run(["clip"], input=text.encode("utf-16-le"), check=True)
    _press_key(0x56, 0x11)


def _wait_for_window(keyword: str, timeout: float = 6.0) -> bool:
    u32, buf = ctypes.windll.user32, ctypes.create_unicode_buffer(256)
    end = time.time() + timeout
    while time.time() < end:
        u32.GetWindowTextW(u32.GetForegroundWindow(), buf, 256)
        if keyword in buf.value.lower():
            return True
        time.sleep(0.25)
    return False


def _verify_whatsapp_send(recipient: str, message: str, gemini_client: Optional[httpx.Client] = None) -> tuple[bool, str]:
    """Verify the ACTIVE right-hand WhatsApp chat header matches recipient AND input box has message."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return False, "API key missing for screen verification"
    try:
        img_b64 = _capture_screen_b64()
        prompt = (
            f"Look at the open WhatsApp window. Check TWO things:\n"
            f"1. Does the TOP CHAT HEADER of the currently open conversation on the right side match '{recipient}' (allow minor spelling differences like Bheem/Bhim, but NEVER match a different person or a group name)?\n"
            f"2. Does the bottom message input box contain '{message}'?\n"
            f"Reply ONLY 'SEND' if BOTH are true. Otherwise reply 'NO: <exact chat name in top header>'."
        )
        ans = "".join(_iter_gemini_tokens(
            "You are a strict safety verifier. Never say SEND unless the open chat header on the right matches the target person.",
            [{"role": "user", "content": prompt}],
            api_key, gemini_client, img_b64,
        )).strip()
        return ans.upper().startswith("SEND"), ans
    except Exception as e:
        return False, str(e)


def _send_whatsapp(recipient: str, message: str, gemini_client: Optional[httpx.Client] = None) -> str:
    recipient = re.sub(r"\s+(?:on|in)\s+whatsapp$", "", recipient.strip(), flags=re.I)
    digits = re.sub(r"[^\d+]", "", recipient)
    if len(digits) >= 8 and digits.lstrip("+").isdigit():
        os.startfile(f"whatsapp://send?phone={digits.lstrip('+')}&text={urllib.parse.quote(message)}")
        if not _wait_for_window("whatsapp"):
            return "WhatsApp did not open in time, sir."
        time.sleep(1.0)
        ok, info = _verify_whatsapp_send(recipient, message, gemini_client)
        if not ok:
            return f"Stopped for safety, sir. {info}"
        _press_key(0x0D)
        return f"Sent WhatsApp message to {recipient}, sir."

    os.startfile("whatsapp:")
    if not _wait_for_window("whatsapp"):
        return "WhatsApp did not open in time, sir."
    _press_key(0x46, 0x11); time.sleep(0.3); _press_key(0x41, 0x11); _paste_text(recipient); time.sleep(1.3)
    _press_key(0x28); _press_key(0x0D); time.sleep(0.6)
    _paste_text(message.strip()); time.sleep(0.4)
    ok, info = _verify_whatsapp_send(recipient, message.strip(), gemini_client)
    if not ok:
        # Clear draft so nothing is left in the wrong chat
        _press_key(0x41, 0x11); _press_key(0x08); _press_key(0x1B)
        return f"Contact {recipient} not verified on screen ({info}), sir, so I did not send the message."
    _press_key(0x0D)
    return f"Sent WhatsApp message to {recipient}, sir."


def _fetch_page_text(url: str, max_chars: int = 3500) -> str:
    r = httpx.get(url if url.startswith("http") else f"https://{url}", follow_redirects=True, timeout=10.0, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    body = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", r.text, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body))).strip()[:max_chars]


def _close_app(target: str) -> str:
    t = re.sub(r"^(?:the|app)\b\s*", "", target.lower().strip(" .!?,"))
    t = re.sub(r"\s+(?:app|then|please|now)$", "", t).strip()
    if t in ("this window", "window", "this", "it"):
        _press_key(0x73, 0x12)  # Alt+F4
        return "Closed active window, sir."
    proc_map = {"chrome": "chrome", "notepad": "notepad", "notes": "notepad", "edge": "msedge", "vs code": "Code", "code": "Code", "calculator": "CalculatorApp", "whatsapp": "WhatsApp"}
    pname = proc_map.get(t, t.replace(" ", ""))
    r = subprocess.run(["powershell", "-NoProfile", "-Command", f"$p=Get-Process -Name '*{pname}*' -ErrorAction SilentlyContinue; if($p){{$p|Stop-Process -Force; 'OK'}}"], capture_output=True, text=True, creationflags=0x08000000)
    return f"Closed {t}, sir." if "OK" in r.stdout else f"{t} is not currently running, sir."


def _run_local_action(cmd: str, gemini_client: Optional[httpx.Client] = None) -> Optional[str]:
    global _LAST_URL
    q = cmd.lower().strip(" .!?,")
    if re.search(r"\bopen\b.+\band\s+(?:open|launch|start)\b", q):
        parts = [p.strip() for p in re.split(r"\s+and\s+", q) if p.strip()]
        outs = [res for p in parts if (res := _run_local_action(p, gemini_client))]
        return " ".join(outs) if outs else None
    if re.fullmatch(r"(?:please\s+|can you\s+)?(?:check|tell me|what(?:'s| is))?\s*(?:the\s+)?(?:current\s+|system\s+)?time(?:\s+is\s+it|\s+now)?", q):
        return f"It is {datetime.datetime.now().strftime('%I:%M %p')}, sir."
    if re.fullmatch(r"(?:what(?:'s| is) (?:the |today'?s )?date|what day is (?:it|today))", q):
        return f"Today is {datetime.datetime.now().strftime('%A, %B %d, %Y')}, sir."
    if re.search(r"\b(?:system status|status of my system|system specs|my specs|my battery|battery level|battery percentage|memory usage|ram usage|diagnostics)\b", q):
        return _system_status()
    if q in ("lock screen", "lock pc", "lock computer", "lock the screen"):
        ctypes.windll.user32.LockWorkStation(); return "Workstation locked, sir."
    if re.fullmatch(r"(?:please\s+|can you\s+)?(?:take a |capture )?screenshot(?:\s+of\s+(?:this|the|my)\s+screen)?", q):
        _press_key(0x2C, 0x5B); return "Screenshot saved to Pictures, sir."
    if ("screenshot" in q or "screen" in q) and "drive" in q:
        sm = re.search(r"(?:sheet\s+(?:named\s+|called\s+)?|into\s+|to\s+)(.+?)(?:\s+sheet)?$", q.split("drive", 1)[-1])
        sheet = re.sub(r"^(?:my|the)\s+", "", sm.group(1).strip(" .!?,")) if sm and "sheet" in q else None
        try:
            import google_workspace as gw
            link, _ = gw.upload_screenshot_and_log(base64.b64decode(_capture_screen_b64()), sheet_name=sheet)
            subprocess.run(["clip"], input=link.encode("utf-16-le"), check=True)
            return f"Uploaded screenshot to Drive, copied link, and updated {sheet}, sir." if sheet else "Uploaded screenshot to Drive and copied the link, sir."
        except Exception as e:
            return str(e)
    if (bm := re.match(r"^(?:please\s+|can you\s+)?click\s+(?:on\s+)?(?:the\s+)?(.+?)(?:\s+button|\s+link)?$", q)):
        import browser_ctrl; return browser_ctrl.click_text(bm.group(1))
    if (fm := re.match(r"^(?:please\s+|can you\s+)?fill\s+(?:in\s+)?(?:the\s+)?(.+?)\s+(?:with|as)\s+(.+)$", cmd.strip(), re.I)):
        import browser_ctrl; return browser_ctrl.fill_field(fm.group(1), fm.group(2))
    if (gm := re.search(r"\b(?:draft|generate|write)\s+(.+?)\s+and\s+paste(?:\s+it)?$", cmd.strip(), re.I)):
        if api_key := os.environ.get("GEMINI_API_KEY"):
            img = _capture_screen_b64() if any(w in q for w in ("this", "screen", "email", "message", "reply")) else ""
            txt = "".join(_iter_gemini_tokens("Write ONLY the requested text. No intro, no quotes, no 'sir'.", [{"role": "user", "content": gm.group(1)}], api_key, gemini_client, img)).strip()
            if txt:
                _paste_text(txt); return "Drafted and pasted, sir."
    if (nm := re.match(r"^(?:please\s+)?save\s+(?:a\s+)?(?:note|file)\s+(?:saying|about|:)?\s*(.+)$", cmd.strip(), re.I)):
        p = os.path.join(os.path.expanduser("~"), "Desktop", f"jarvis_note_{datetime.datetime.now().strftime('%H%M%S')}.txt")
        with open(p, "w", encoding="utf-8") as f:
            f.write(nm.group(1))
        return "Saved note to Desktop, sir."
    wa = re.search(r"\b(?:send\s+(?:a\s+)?(?:whatsapp\s+)?message\s+to|whatsapp\s+to|message)\s+(.+?)\s+(?:(?:on|in)\s+whatsapp\s+)?(?:saying|that|:)[,:\s]+(.+)$", cmd, re.I)
    if wa and ("whatsapp" in q or "message" in q):
        return _send_whatsapp(wa.group(1), wa.group(2).strip(" \"'"), gemini_client)
    for phrase, (vk, mod) in _BROWSER_KEYS.items():
        if re.fullmatch(rf"(?:please\s+|can you\s+)?{re.escape(phrase)}", q):
            _press_key(vk, mod); return "Done, sir."
    for phrase, vk in _MEDIA_KEYS.items():
        if re.fullmatch(rf"(?:please\s+|can you\s+|play\s+(?:the\s+)?)?{re.escape(phrase)}(?:\s+(?:music|song|video|track|media|audio|it|on youtube))?", q):
            for _ in range(3 if "volume" in phrase else 1):
                _press_key(vk)
            return "Done, sir."
    yt = re.search(r"\b(?:search youtube for|youtube search)\s+(.+?)(?:\s+on youtube)?$|\bsearch\s+(.+?)\s+on youtube$|^(?:please\s+|can you\s+|could you\s+|open youtube and\s+)?play\s+(.+?)(?:\s+on youtube)?$", q)
    if yt:
        query = (yt.group(1) or yt.group(2) or yt.group(3)).strip()
        target_url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query)
        if yt.group(3) or " play " in q:
            try:
                vid = re.search(r'"videoId":"([A-Za-z0-9_-]{11})"', httpx.get(target_url, timeout=5.0, headers={"User-Agent": "Mozilla/5.0"}).text)
                if vid:
                    target_url = f"https://www.youtube.com/watch?v={vid.group(1)}"
            except Exception:
                pass
        _LAST_URL = target_url; webbrowser.open(target_url)
        return f"Playing {query} on YouTube, sir." if "watch?v=" in target_url else f"Searching YouTube for {query}, sir."
    if tp := re.match(r"^type\s+(.+)$", cmd.strip(), re.I):
        _paste_text(tp.group(1)); return "Typed, sir."
    if m := re.search(r"\b(?:open|launch|start)\s+(.+?)\s+in\s+browser$", q):
        import browser_ctrl
        t = m.group(1).strip()
        return browser_ctrl.open_url(_APPS.get(t, t if "." in t else f"{t}.com"))
    if re.fullmatch(r"(?:please\s+|can you\s+)?search youtube", q):
        return _open_target("youtube")
    if " and " not in q and (cm := re.match(r"^(?:please\s+|can you\s+)?close\s+(.+)$", q)):
        if cm.group(1).strip() != "tab":
            return _close_app(cm.group(1))
    if " and " not in q and (m := re.search(r"\b(?:open|launch|start)\s+(.+?)(?:\s+(?:for me|please|then|now|in that|in it))*$", q)):
        return _open_target(m.group(1))
    if q in _APPS:
        return _open_target(q)
    if " and " not in q and (m := re.search(r"\b(?:search for|google|look up)\s+(.+?)(?:\s+for me|\s+please)?$", q)):
        _LAST_URL = "https://www.google.com/search?q=" + urllib.parse.quote_plus(m.group(1))
        webbrowser.open(_LAST_URL)
        return f"Searching for {m.group(1)}, sir."
    return None


def _route_intent(cmd: str, gemini_client: Optional[httpx.Client]) -> Optional[str]:
    """Use Gemini to understand natural multi-step PC/browser intentions when regexes don't match."""
    global _LAST_URL
    api_key = os.environ.get("GEMINI_API_KEY")
    q = cmd.lower()
    if not api_key or not re.search(r"\b(?:open|close|search|write|type|note|notes|chrome|browser|youtube|whatsapp|paste|launch|start|send|screenshot|tab|website)\b", q):
        return None
    if re.search(r"\b(?:summarize|summary|what'?s on|my screen|on screen|proofread|check my|review my|how do i|what is|who are)\b", q):
        return None
    sys_msg = (
        'Intent router for a Windows assistant. Return ONLY raw JSON: {"steps":[...],"reply":"short confirmation ending with sir."} '
        'or {"steps":[]}. Allowed steps: {"type":"open","target":"app or url"}, {"type":"close","target":"app"}, '
        '{"type":"search","query":"..."}, {"type":"youtube","query":"..."}, {"type":"write_app","app":"notepad","text":"..."}, '
        '{"type":"paste","text":"..."}, {"type":"screenshot"}, {"type":"whatsapp","to":"name","msg":"..."}. '
        'If the user asks to write/note something on notes/notepad, use write_app with app="notepad" and generate the actual text. '
        'If it is just conversation/question, return {"steps":[]}.'
    )
    try:
        parts = [{"text": cmd}]
        if "this " in q:
            try:
                parts.append({"inlineData": {"mimeType": "image/jpeg", "data": _capture_screen_b64()}})
            except Exception:
                pass
        cl = gemini_client or httpx.Client(timeout=15.0)
        r = cl.post(
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
            headers={"x-goog-api-key": api_key},
            json={"systemInstruction": {"parts": [{"text": sys_msg}]}, "contents": [{"role": "user", "parts": parts}], "generationConfig": {"maxOutputTokens": 200, "temperature": 0.1}},
            timeout=12.0,
        )
        r.raise_for_status()
        raw = re.sub(r"^```(?:json)?|```$", "", r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()).strip()
        plan = json.loads(raw)
        steps = plan.get("steps") or []
        if not steps:
            return None
        for s in steps[:4]:
            t = s.get("type")
            if t == "open": _open_target(s.get("target", ""))
            elif t == "close": _close_app(s.get("target", ""))
            elif t == "search":
                _LAST_URL = "https://www.google.com/search?q=" + urllib.parse.quote_plus(s.get("query", ""))
                webbrowser.open(_LAST_URL)
            elif t == "youtube":
                _LAST_URL = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(s.get("query", ""))
                webbrowser.open(_LAST_URL)
            elif t == "write_app":
                app = s.get("app", "notepad")
                _open_target(app)
                _wait_for_window("notepad" if "note" in app.lower() else app.lower(), 4.0)
                time.sleep(0.3); _paste_text(s.get("text", ""))
            elif t == "paste": _paste_text(s.get("text", ""))
            elif t == "screenshot": _press_key(0x2C, 0x5B)
            elif t == "whatsapp": return _send_whatsapp(s.get("to", ""), s.get("msg", ""), gemini_client)
        return plan.get("reply") or "Done, sir."
    except Exception:
        return None


def _speak_async_worker(q: queue.Queue, speak_fn):
    while (item := q.get()) is not None:
        try: speak_fn(item)
        except Exception: pass
        finally: q.task_done()
    q.task_done()


def _synth_worker(text_q: queue.Queue, audio_q: queue.Queue, synth_fn):
    while (item := text_q.get()) is not None:
        try:
            if (res := synth_fn(item)) and res[0]:
                audio_q.put(res)
        except Exception:
            pass
        finally:
            text_q.task_done()
    audio_q.put(None); text_q.task_done()


def _play_worker(audio_q: queue.Queue, play_fn):
    while (item := audio_q.get()) is not None:
        try: play_fn(*item)
        except Exception: pass
        finally: audio_q.task_done()
    audio_q.task_done()


def _capture_screen_b64() -> str:
    """Capture primary Windows screen as base64 JPEG using built-in .NET (zero extra deps)."""
    ps = (
        "$ErrorActionPreference='Stop';"
        "Add-Type -MemberDefinition '[DllImport(\"user32.dll\")]public static extern bool SetProcessDPIAware();' -Name U -Namespace W;"
        "[W.U]::SetProcessDPIAware()|Out-Null;"
        "Add-Type -AssemblyName System.Windows.Forms,System.Drawing;"
        "$b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds;"
        "$bmp=New-Object System.Drawing.Bitmap($b.Width,$b.Height);"
        "$g=[System.Drawing.Graphics]::FromImage($bmp);"
        "$g.CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size);"
        "$ms=New-Object System.IO.MemoryStream;"
        "$bmp.Save($ms,[System.Drawing.Imaging.ImageFormat]::Jpeg);"
        "[Convert]::ToBase64String($ms.ToArray())"
    )
    return subprocess.check_output(["powershell", "-NoProfile", "-Command", ps], creationflags=0x08000000).decode().strip()


def _iter_gemini_tokens(sys_prompt: str, msgs: list[dict], api_key: str, gemini_client: Optional[httpx.Client] = None, image_b64: str = ""):
    contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]} for m in msgs]
    if image_b64 and contents:
        contents[-1]["parts"].append({"inlineData": {"mimeType": "image/jpeg", "data": image_b64}})
    payload = {"systemInstruction": {"parts": [{"text": sys_prompt}]}, "contents": contents, "generationConfig": {"maxOutputTokens": 140 if image_b64 else 90, "temperature": 0.4}}
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:streamGenerateContent?alt=sse"
    cl = gemini_client or httpx.Client(timeout=20.0)
    try:
        with cl.stream("POST", url, headers={"x-goog-api-key": api_key}, json=payload) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines():
                if line.startswith("data:"):
                    for part in json.loads(line[5:].strip()).get("candidates", [{}])[0].get("content", {}).get("parts", []):
                        if part.get("text"):
                            yield part["text"]
    finally:
        if gemini_client is None:
            cl.close()


def _iter_ollama_tokens(sys_prompt: str, msgs: list[dict], client: httpx.Client):
    try:
        client.get("/api/tags", timeout=1.0)
    except Exception:
        subprocess.Popen(["ollama", "serve"], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(30):
            time.sleep(0.5)
            try:
                client.get("/api/tags", timeout=0.5); break
            except Exception:
                pass
    payload = {"model": "qwen3.5:2b", "messages": [{"role": "system", "content": sys_prompt}] + msgs, "stream": True, "keep_alive": "30m", "options": {"num_predict": 55, "num_ctx": 1024, "temperature": 0.4}, "think": False}
    with client.stream("POST", "/api/chat", json=payload) as resp:
        for line in resp.iter_lines():
            if line and (tok := json.loads(line).get("message", {}).get("content", "")):
                yield tok


def stream_llm_response(prompt: str, history: list[dict], client: httpx.Client, speak_fn, gemini_client: Optional[httpx.Client] = None, synth_fn=None, play_fn=None, image_b64: str = "") -> str:
    import jarvis_skills as js
    sys_prompt = "You are JARVIS, a helpful Windows PC voice assistant. Always address the user as 'sir' and answer concisely in 1 or 2 sentences. Never claim you opened an app/website or invent fake deliveries, purchases, bank accounts, or hardware specs." + js.get_memory_context()
    msgs = history[-4:] + [{"role": "user", "content": prompt}]
    tts_q: queue.Queue[Optional[str]] = queue.Queue()
    if synth_fn and play_fn:
        audio_q: queue.Queue = queue.Queue()
        workers = [threading.Thread(target=_synth_worker, args=(tts_q, audio_q, synth_fn), daemon=True), threading.Thread(target=_play_worker, args=(audio_q, play_fn), daemon=True)]
    else:
        workers = [threading.Thread(target=_speak_async_worker, args=(tts_q, speak_fn), daemon=True)]
    for w in workers: w.start()

    full_reply, buf, sent_re, api_key = "", "", re.compile(r"([^.!?]+[.!?])"), os.environ.get("GEMINI_API_KEY")

    def _consume(tokens):
        nonlocal full_reply, buf
        for tok in tokens:
            buf += tok; full_reply += tok
            if (m := sent_re.search(buf)) and len(buf) >= 220:
                tts_q.put(m.group(1).strip()); buf = buf[m.end():]

    try:
        _consume(_iter_gemini_tokens(sys_prompt, msgs, api_key, gemini_client, image_b64) if api_key else _iter_ollama_tokens(sys_prompt, msgs, client))
    except Exception:
        if api_key and not full_reply:
            _consume(_iter_ollama_tokens(sys_prompt, msgs, client))
        else:
            raise
    finally:
        if buf.strip(): tts_q.put(buf.strip())
        tts_q.put(None)
        for w in workers: w.join()
    return full_reply.strip()


def _transcribe_audio(audio: bytes, gemini_client: httpx.Client, session, stt_box: list) -> str:
    """Transcribe via Gemini native audio first (high accent accuracy), lazy Whisper fallback if offline."""
    if api_key := os.environ.get("GEMINI_API_KEY"):
        try:
            payload = {
                "contents": [{"role": "user", "parts": [
                    {"text": "Transcribe the exact spoken words in this audio. If there is only silence, background noise, or unintelligible sound, reply EMPTY. Output ONLY the transcription."},
                    {"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(audio).decode()}},
                ]}],
                "generationConfig": {"maxOutputTokens": 60, "temperature": 0.0},
            }
            r = gemini_client.post(
                "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
                headers={"x-goog-api-key": api_key},
                json=payload,
                timeout=15.0,
            )
            r.raise_for_status()
            txt = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            return "" if txt.upper() in ("EMPTY", "NONE", "SILENCE") else txt
        except Exception:
            pass
    if stt_box[0] is None:
        stt_box[0] = session.get_stt_backend()
    if stt_box[0] is not None:
        res = stt_box[0].transcribe(audio, format="wav")
        return res.text.strip() if res else ""
    return ""


def _run_assistant(hud, wake_event: threading.Event, text_q: queue.Queue, toggle_ev: threading.Event, stop_ev: threading.Event):
    from openjarvis.core.config import load_config
    from openjarvis.cli._voice_chat import VoiceSession, speak
    from openjarvis.speech.voice_io import play_wav

    def ui_state(st: str, detail: str = ""):
        if hud: hud.set_state(st, detail)

    def ui_log(who: str, txt: str):
        if hud: hud.log(who, txt)

    ui_state("initializing", "Loading voice & AI...")
    session = VoiceSession(load_config())
    stt_box = [None if os.environ.get("GEMINI_API_KEY") else session.get_stt_backend()]
    tts = session.get_tts_backend()
    if not tts:
        if hud and not stop_ev.is_set(): hud.close()
        return

    vid, spd = session.voice_for_backend(tts, console)
    synth_kw = {"output_format": "wav", "speed": spd, **({"voice_id": vid} if vid else {})}
    synth_chunk = lambda text: (r.audio, r.sample_rate) if (r := tts.synthesize(text, **synth_kw)) and r.audio else None
    ack_wav = b""

    def say_hud(text: str):
        ui_state("speaking", text)
        speak(text, console, session)

    def play_hud(audio: bytes, sr: int):
        ui_state("speaking", "Speaking...")
        play_wav(audio, sr)

    last_trig = [0.0]
    def on_hotkey():
        if time.time() - last_trig[0] > 0.4:
            last_trig[0] = time.time(); wake_event.set()

    hotkey = Win32GlobalHotkeyListener(on_hotkey)
    hotkey.start(); hotkey.ready.wait(2.0)

    noise_floor = _calibrate_noise_floor()
    ui_log("JARVIS", "Jarvis is online, sir.")
    say_hud("Jarvis is online, sir.")

    history: list[dict] = []
    http_client = httpx.Client(base_url="http://127.0.0.1:11434", timeout=45.0)
    gemini_client = httpx.Client(timeout=20.0)
    active, printed_prompt, pending_code = True, False, None

    try:
        while not stop_ev.is_set():
            if toggle_ev.is_set():
                toggle_ev.clear(); active = not active; printed_prompt = False
                ui_state("listening" if active else "standby", "Listening..." if active else "Standby: Say Hey Jarvis or press Ctrl+J")
                continue
            if not text_q.empty():
                cmd = text_q.get_nowait()
            else:
                if not printed_prompt:
                    console.print(f"\n[dim cyan]{'[Listening...]' if active else '[Standby: Say Hey Jarvis or press Ctrl+J...]'}[/dim cyan]")
                    ui_state("listening" if active else "standby", "Listening..." if active else "Standby: Say Hey Jarvis or press Ctrl+J")
                    printed_prompt = True
                wake_event.clear()
                lvl_cb = hud.set_level if hud else None
                audio, aborted = record_until_silence(abort_event=wake_event, threshold=noise_floor, level_cb=lvl_cb)
                if stop_ev.is_set():
                    break
                if toggle_ev.is_set():
                    continue
                if not text_q.empty():
                    cmd = text_q.get_nowait()
                elif aborted or wake_event.is_set():
                    wake_event.clear(); active = True; cmd = ""
                    console.print("[bold green]>> Hotkey (Ctrl+J) detected![/bold green]")
                elif audio and len(audio) >= 12000:
                    ui_state("thinking", "Transcribing speech...")
                    if not (txt := _transcribe_audio(audio, gemini_client, session, stt_box)):
                        printed_prompt = False; continue
                    is_wake, stripped = matches_wake_word(txt)
                    if active:
                        cmd = stripped if is_wake else txt
                    elif is_wake:
                        active, cmd = True, stripped
                        console.print(f"[dim]Heard:[/dim] \"{txt}\"\n[bold green]>> Wake word detected![/bold green]")
                    else:
                        printed_prompt = False; continue
                else:
                    continue

            printed_prompt = False
            if not cmd:
                ui_state("speaking", "Yes, sir?")
                if ack_wav: play_wav(ack_wav, 24000)
                else: speak("Yes, sir?", console, session)
                wake_event.clear()
                ui_state("listening", "Listening for command...")
                cmd_audio, _ = record_until_silence(abort_event=wake_event, startup_silence_seconds=6.0, threshold=noise_floor, level_cb=(hud.set_level if hud else None))
                if not cmd_audio: continue
                ui_state("thinking", "Transcribing...")
                cmd = _transcribe_audio(cmd_audio, gemini_client, session, stt_box)
            if not cmd:
                continue

            console.print(f"[bold yellow]Command:[/bold yellow] {cmd}")
            ui_log("You", cmd)
            lower = cmd.lower().strip(" .!?,")
            if _EXIT_RE.fullmatch(lower):
                ui_log("JARVIS", "Powering down. Goodbye, sir.")
                say_hud("Powering down. Goodbye, sir."); break
            if _SLEEP_RE.fullmatch(lower):
                active = False
                ui_log("JARVIS", "Going to standby, sir.")
                say_hud("Going to standby, sir."); continue
            if pending_code:
                task, pending_code = pending_code, None
                if lower in ("yes", "confirm", "run it", "proceed"):
                    try:
                        import jarvis_skills as js
                        ui_state("working", f"Running {task.get('lang', 'code')}...")
                        out = js.exec_code_task(task)
                        console.print(f"[bold green]Jarvis:[/bold green] {out}")
                        ui_log("JARVIS", out); say_hud(out)
                    except Exception as e:
                        ui_log("JARVIS", f"Execution error: {e}"); say_hud("Execution failed, sir.")
                    continue
                if lower in ("no", "cancel", "stop", "abort"):
                    ui_log("JARVIS", "Cancelled, sir."); say_hud("Cancelled, sir."); continue

            skill_prompt = None
            try:
                import jarvis_skills as js
                ui_state("working", f"Executing: {cmd[:48]}")
                instant, skill_prompt = js.handle_skill(cmd, lambda m: (ui_log("JARVIS", m), say_hud(m)), _LAST_URL)
                if not instant and not skill_prompt:
                    instant = _run_local_action(cmd, gemini_client)
                if not instant and not skill_prompt and (planned := js.plan_code_task(cmd, gemini_client)):
                    pending_code = planned
                    msg = f"Ready to {planned.get('summary', 'run script')}, sir. Say confirm to run it."
                    console.print(f"[dim]{planned['lang']}: {planned['code']}[/dim]\n[bold green]Jarvis:[/bold green] {msg}")
                    ui_log("JARVIS", f"[{planned['lang']}]\n{planned['code']}\n\n{msg}")
                    say_hud(msg); continue
                if not instant and not skill_prompt:
                    instant = _route_intent(cmd, gemini_client)
                if instant:
                    console.print(f"[bold green]Jarvis:[/bold green] {instant}")
                    ui_log("JARVIS", instant)
                    say_hud(instant); continue
            except Exception as e:
                console.print(f"[bold red]Action error:[/bold red] {e}")
                ui_log("JARVIS", f"Action failed: {e}")
                say_hud("Action failed, sir.")
                continue

            prompt_for_llm, screen_b64 = skill_prompt or cmd, ""
            if skill_prompt:
                pass
            elif re.search(r"\b(?:my screen|on screen|on the screen|see my screen|look at my screen|what'?s on (?:my )?screen|this window|guide me|help me with this|proofread|check my|review my)\b", lower):
                try:
                    ui_state("working", "Capturing screen...")
                    console.print("[dim]Capturing screen...[/dim]")
                    screen_b64 = _capture_screen_b64()
                except Exception as e:
                    console.print(f"[dim red]Screen capture failed: {e}[/dim red]")
            elif "browser page" in lower or "check this page" in lower:
                try:
                    import browser_ctrl
                    if browser_ctrl._page and not browser_ctrl._page.is_closed():
                        ui_state("working", "Reading browser page...")
                        title, url, body = browser_ctrl.read_page()
                        prompt_for_llm = f"{cmd}\n\nPage: {title} ({url})\nContent:\n{body}"
                except Exception:
                    pass
            elif "summarize" in lower or "summary" in lower:
                url_m = re.search(r"(https?://\S+|\b[a-z0-9-]+\.[a-z]{2,}\S*)", lower)
                site_m = re.search(r"\b(?:summarize|summary of)\s+(?:the\s+)?(.+?)(?:\s+page|\s+website|\s+site)?$", lower)
                target_url = url_m.group(1) if url_m else (_APPS.get(site_m.group(1), "") if site_m else "")
                if not target_url.startswith("http"): target_url = _LAST_URL
                if target_url.startswith("http"):
                    try:
                        ui_state("working", f"Fetching {target_url}...")
                        console.print(f"[dim]Fetching {target_url}...[/dim]")
                        prompt_for_llm = f"Summarize this webpage concisely in 2 sentences for the user:\n\n{_fetch_page_text(target_url)}"
                    except Exception as e:
                        console.print(f"[dim red]Fetch failed: {e}[/dim red]")
                else:
                    try:
                        ui_state("working", "Capturing screen...")
                        console.print("[dim]Capturing screen...[/dim]")
                        screen_b64 = _capture_screen_b64()
                    except Exception:
                        pass

            console.print("[dim cyan][Jarvis responding...][/dim cyan]")
            ui_state("thinking", "Thinking...")
            try:
                reply = stream_llm_response(prompt_for_llm, history, http_client, say_hud, gemini_client, synth_chunk, play_hud, screen_b64)
                console.print(f"[bold green]Jarvis:[/bold green] {reply}")
                ui_log("JARVIS", reply)
                history.extend([{"role": "user", "content": cmd}, {"role": "assistant", "content": reply}])
            except Exception as e:
                console.print(f"[bold red]Inference error:[/bold red] {e}")
                ui_state("error", str(e)[:60])
                say_hud("An error occurred, sir.")
    except KeyboardInterrupt:
        pass
    finally:
        hotkey.stop(); http_client.close(); gemini_client.close()
        if hud and not stop_ev.is_set(): hud.close()
        try:
            import browser_ctrl; browser_ctrl.close()
        except Exception:
            pass


def main():
    console.print(Panel.fit("[bold cyan]Jarvis Fast Voice Assistant[/bold cyan]\n[green]Mode:[/green] Always listening once online ([bold white]Ctrl+J[/bold white] to wake/interrupt)\n[dim]Say 'go to sleep' for standby, or Ctrl+C / 'exit' to quit.[/dim]", border_style="cyan"))
    wake_event, text_q, toggle_ev, stop_ev = threading.Event(), queue.Queue(), threading.Event(), threading.Event()
    if "--no-gui" in sys.argv:
        _run_assistant(None, wake_event, text_q, toggle_ev, stop_ev)
        return
    from jarvis_hud import JarvisHUD
    hud = JarvisHUD(
        on_command=lambda t: (text_q.put(t), wake_event.set()),
        on_toggle_sleep=lambda: (toggle_ev.set(), wake_event.set()),
        on_close=lambda: (stop_ev.set(), wake_event.set()),
    )
    worker = threading.Thread(target=_run_assistant, args=(hud, wake_event, text_q, toggle_ev, stop_ev), daemon=True)
    worker.start()
    try:
        hud.run()
    except KeyboardInterrupt:
        stop_ev.set(); wake_event.set()
    worker.join(timeout=1.5)
    os._exit(0)


if __name__ == "__main__":
    main()
