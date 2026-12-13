"""Leon-inspired skills for Jarvis: Memory, Timers, To-Do, Weather/Web, YouTube Summary."""

from __future__ import annotations

import html, json, os, re, subprocess, sys, threading, time, urllib.parse
from typing import Callable, Optional
import httpx

_DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_data.json")
_DATA_LOCK = threading.Lock()


def _load_data() -> dict:
    with _DATA_LOCK:
        if os.path.exists(_DATA_FILE):
            try:
                with open(_DATA_FILE, encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {"memory": [], "todos": []}


def _save_data(data: dict) -> None:
    with _DATA_LOCK:
        with open(_DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)


def get_memory_context() -> str:
    mems = _load_data().get("memory", [])
    return " Known user facts: " + "; ".join(mems[-15:]) + "." if mems else ""


def summarize_youtube(url: str) -> str:
    """Fetch YouTube transcript (captionTracks) or metadata for summarization."""
    r = httpx.get(url, timeout=10.0, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    title_m = re.search(r"<title>(.*?)</title>", r.text, re.S | re.I)
    title = html.unescape(title_m.group(1)).replace(" - YouTube", "").strip() if title_m else url
    cap_m = re.search(r'"captionTracks":\[\{"baseUrl":"([^"]+)"', r.text)
    if cap_m:
        cap_url = cap_m.group(1).encode("utf-8").decode("unicode_escape")
        xml_txt = httpx.get(cap_url, timeout=10.0).text
        transcript = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", xml_txt))).strip()
        return f"Title: {title}\nTranscript:\n{transcript[:4000]}"
    desc_m = re.search(r'"shortDescription":"((?:[^"\\]|\\.)*)"', r.text)
    desc = desc_m.group(1).encode("utf-8").decode("unicode_escape") if desc_m else ""
    return f"Title: {title}\nDescription:\n{desc[:2500]}"


def handle_skill(cmd: str, notify_cb: Callable[[str], None], last_url: str = "") -> tuple[Optional[str], Optional[str]]:
    """Return (instant_reply, llm_prompt_override). Either may be None."""
    q = cmd.lower().strip(" .!?,")

    # 1. Persistent Memory
    if m := re.match(r"^(?:please\s+)?remember\s+(?:that\s+)?(.+)$", cmd.strip(), re.I):
        fact = m.group(1).strip(" .")
        d = _load_data()
        if fact not in d["memory"]:
            d["memory"].append(fact)
            _save_data(d)
        return f"I will remember that {fact}, sir.", None
    if re.fullmatch(r"(?:what do you remember|show (?:my )?memory|list memories)", q):
        mems = _load_data().get("memory", [])
        return ("I remember: " + "; ".join(mems) + ", sir.") if mems else ("I have no saved memories yet, sir.", None)[0], None
    if m := re.match(r"^(?:please\s+)?forget\s+(?:about\s+)?(.+)$", q):
        term, d = m.group(1).strip(), _load_data()
        before = len(d["memory"])
        d["memory"] = [x for x in d["memory"] if term not in x.lower()]
        _save_data(d)
        return (f"Forgotten {before - len(d['memory'])} item(s), sir." if len(d["memory"]) < before else f"Nothing matching {term} in memory, sir."), None

    # 2. Timers & Reminders
    tm = re.search(r"\b(?:set\s+(?:a\s+)?)?(?:timer|remind(?:er)?(?:\s+me)?)\s+(?:for|in)\s+(\d+)\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?)(?:\s+(?:to|about)\s+(.+))?$", q)
    if not tm:
        tm = re.search(r"\bset\s+(?:a\s+)?(\d+)\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?)\s+timer(?:\s+(?:for|to)\s+(.+))?$", q)
    if tm:
        n, unit, label = int(tm.group(1)), tm.group(2), (tm.group(3) or "your timer is up").strip()
        secs = n * (3600 if unit.startswith("h") else 60 if unit.startswith("m") else 1)
        msg = f"Reminder, sir: {label}." if tm.group(3) else f"Sir, your {n} {unit} timer is complete."
        threading.Timer(secs, lambda: notify_cb(msg)).start()
        return f"Timer set for {n} {unit}, sir.", None

    # 3. To-Do List
    if m := re.match(r"^(?:please\s+)?add\s+(.+?)\s+to\s+(?:my\s+)?to-?do(?:\s+list)?$", cmd.strip(), re.I):
        item, d = m.group(1).strip(" ."), _load_data()
        d["todos"].append(item); _save_data(d)
        return f"Added {item} to your to-do list, sir.", None
    if re.search(r"\b(?:what(?:'s| is) on|show|read|list)\s+(?:my\s+)?(?:to-?do(?:\s+list)?|tasks)\b", q):
        todos = _load_data().get("todos", [])
        return ("Your to-do list has: " + ", ".join(todos) + ", sir.") if todos else "Your to-do list is empty, sir.", None
    if m := re.match(r"^(?:please\s+)?(?:mark|complete|remove|delete)\s+(.+?)(?:\s+as\s+done|\s+from\s+(?:my\s+)?to-?do(?:\s+list)?)?$", q):
        if "to-do" in q or "todo" in q or "done" in q:
            term, d = m.group(1).strip(), _load_data()
            before = len(d["todos"])
            d["todos"] = [x for x in d["todos"] if term not in x.lower()]
            _save_data(d)
            return (f"Removed {term} from your to-do list, sir." if len(d["todos"]) < before else f"Could not find {term} on your to-do list, sir."), None

    # 4. Live Weather & Site Down Check
    if wm := re.search(r"\bweather(?:\s+in|\s+for|\s+at)?\s*([a-zA-Z\s]*)$", q):
        city = urllib.parse.quote(wm.group(1).strip())
        try:
            res = httpx.get(f"https://wttr.in/{city}?format=%l:+%C,+%t,+humidity+%h,+wind+%w", timeout=6.0, headers={"User-Agent": "curl/8.0"})
            if res.status_code == 200 and res.text.strip():
                return f"{res.text.strip()}, sir.", None
        except Exception:
            pass
        return "I could not fetch the weather right now, sir.", None
    if dm := re.fullmatch(r"(?:is\s+)?([a-z0-9.-]+)\s+(?:down|up|reachable|working)", q):
        site = dm.group(1) if "." in dm.group(1) else f"{dm.group(1)}.com"
        try:
            t0 = time.perf_counter()
            r = httpx.get(f"https://{site}", timeout=5.0, follow_redirects=True)
            ms = int((time.perf_counter() - t0) * 1000)
            return f"{site} is up (HTTP {r.status_code}, {ms} ms), sir.", None
        except Exception:
            return f"{site} appears unreachable right now, sir.", None

    # 5. YouTube Video Summarizer
    if "youtube" in q and ("summarize" in q or "summary" in q):
        url_m = re.search(r"(https?://(?:www\.)?(?:youtube\.com|youtu\.be)/\S+)", cmd)
        yt_url = url_m.group(1) if url_m else (last_url if "youtube.com/watch" in last_url or "youtu.be/" in last_url else "")
        if yt_url:
            try:
                return None, f"Summarize this YouTube video concisely in 2 or 3 sentences for the user:\n\n{summarize_youtube(yt_url)}"
            except Exception as e:
                return f"Could not read that YouTube video: {e}", None

    return None, None


def plan_code_task(cmd: str, gemini_client: httpx.Client) -> Optional[dict]:
    """Generate a minimal Python/PowerShell snippet when asked to run a script/organize/check PC."""
    q = cmd.lower()
    if not re.search(r"\b(?:run (?:a )?(?:python|powershell|shell|command|script)|execute |organize (?:my )?(?:downloads|desktop|folder)|clean up (?:my )?(?:downloads|folder)|which process is using|find large files)\b", q):
        return None
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return None
    payload = {
        "systemInstruction": {"parts": [{"text": 'Return ONLY raw JSON: {"lang":"powershell"|"python","summary":"short 5-word action","code":"..."}. Safe Windows code only.'}]},
        "contents": [{"role": "user", "parts": [{"text": cmd}]}],
        "generationConfig": {"maxOutputTokens": 260, "temperature": 0.1},
    }
    r = gemini_client.post(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
        headers={"x-goog-api-key": api_key},
        json=payload,
        timeout=15.0,
    )
    r.raise_for_status()
    raw = re.sub(r"^```(?:json)?|```$", "", r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()).strip()
    data = json.loads(raw)
    return data if isinstance(data, dict) and data.get("code") else None


_DANGEROUS_RE = re.compile(r"\b(?:remove-item|rm\s+-rf|rmdir|del\s+/|format\s+|reg\s+delete|shutil\.rmtree|os\.remove|os\.unlink|stop-process)\b", re.I)


def exec_code_task(task: dict) -> str:
    if _DANGEROUS_RE.search(task.get("code", "")):
        return "Blocked potentially destructive command for your safety, sir."
    args = [sys.executable, "-c", task["code"]] if task.get("lang") == "python" else ["powershell", "-NoProfile", "-Command", task["code"]]
    res = subprocess.run(args, capture_output=True, text=True, timeout=20)
    out = (res.stdout or res.stderr or "").strip()
    return (out[:260] + ("..." if len(out) > 260 else "")) if out else "Task completed, sir."
