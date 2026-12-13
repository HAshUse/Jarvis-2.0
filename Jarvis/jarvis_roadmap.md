# Jarvis Full Feature Roadmap

A detailed breakdown of what it takes to make Jarvis a fully functional AI assistant.

---

## Current State (What Jarvis Can Already Do ✅)
| Feature | Status | Powered By |
|---|---|---|
| Voice commands (listen & speak) | ✅ Done | Groq Whisper + Edge TTS |
| Open/Close apps | ✅ Done | PyAutoGUI |
| Play YouTube videos | ✅ Done | Webbrowser |
| Send WhatsApp messages (by name) | ✅ Done | PyAutoGUI |
| Task management (add/list/complete) | ✅ Done | Local JSON |
| Screen awareness ("see my screen") | ✅ Done | Gemini 2.5 Flash |
| Dynamic code execution | ✅ Done | Groq LLM |
| Conversation memory (per session) | ✅ Done | In-memory chat history |

---

## Proposed New Features

### 1. 🧠 Long-Term Memory (Learn & Remember Things)
> "Jarvis, remember that my meeting with Pralip is every Tuesday at 3 PM"

**What it means:** Jarvis should remember facts, preferences, and context across sessions — even after restarting.

**How to implement:**
- Create a `memory.json` file (like `tasks.json`) that stores key-value facts.
- Add intents: `REMEMBER_FACT` and `RECALL_FACT`.
- Inject the memory contents into the LLM system prompt so Jarvis "knows" them during conversations.

| Item | Detail |
|---|---|
| **Difficulty** | Easy |
| **Time** | ~1 hour |
| **Cost** | Free (local JSON file) |

---

### 2. 🗣️ Voice Recognition (Identify Who Is Speaking)
> Jarvis recognizes that Bhaskar is speaking vs. a stranger

**What it means:** Speaker identification — Jarvis can tell *who* is talking.

**How to implement:**
- Record voice samples (enrollments) from each person you want recognized.
- Use a speaker embedding model (like `pyannote/speaker-diarization` or `resemblyzer`) to create a voiceprint for each person.
- Before processing a command, compare the current voice against stored voiceprints.

| Item | Detail |
|---|---|
| **Difficulty** | Medium-Hard |
| **Time** | ~4-6 hours |
| **Cost** | Free (runs locally on CPU, no API needed) |
| **Accuracy** | ~85-90% with good mic |

> [!WARNING]
> This works best with a dedicated microphone and relatively quiet environment. Laptop mics in noisy rooms will reduce accuracy significantly.

---

### 3. 📷 Camera Access (See Through Webcam)
> "Jarvis, who is standing in front of the camera?" or "Jarvis, take a photo"

**What it means:** Jarvis can capture images from your webcam and analyze them using Gemini Vision.

**How to implement:**
- Use `opencv-python` (`cv2.VideoCapture`) to capture a frame from the webcam.
- Send the frame to Gemini 2.5 Flash for analysis (same as screen analysis).
- Add a new intent: `ANALYZE_CAMERA`.

| Item | Detail |
|---|---|
| **Difficulty** | Easy |
| **Time** | ~1 hour |
| **Cost** | Same as screen analysis (~free on Gemini free tier) |

---

### 4. 🖥️ Continuous Screen Awareness
> Jarvis periodically looks at the screen and proactively helps

**What it means:** Instead of only looking when asked, Jarvis continuously monitors your screen in the background.

**How to implement:**
- Run a background thread that takes a screenshot every 30-60 seconds.
- Send it to Gemini with a prompt like "Has anything important or unusual appeared?"
- If yes, Jarvis proactively speaks up.

| Item | Detail |
|---|---|
| **Difficulty** | Medium |
| **Time** | ~2-3 hours |
| **Cost** | ~1,440 requests/day at 1/min = uses most of free tier quota. Would need paid tier (~$0.01-0.03/day) |

> [!CAUTION]
> This will burn through your free tier Gemini quota very quickly. Not recommended unless you enable paid billing.

---

### 5. 🔔 Scheduled Reminders & Alarms
> "Jarvis, remind me to call mom at 5 PM"

**What it means:** Jarvis can set time-based reminders that trigger at a specific time.

**How to implement:**
- Extend the task system to include a `remind_at` datetime field.
- Run a background thread that checks every 30 seconds if any reminder is due.
- When a reminder fires, Jarvis speaks it aloud.

| Item | Detail |
|---|---|
| **Difficulty** | Easy-Medium |
| **Time** | ~2 hours |
| **Cost** | Free |

---

## Cost Summary

| Tier | Monthly Cost | What You Get |
|---|---|---|
| **Current (Free)** | ₹0 | ~1,500 Gemini vision requests/day, unlimited Groq text/voice |
| **Light Usage (Paid)** | ~₹50-100/month | Higher Gemini limits, smoother experience |
| **Heavy Usage (Paid)** | ~₹200-500/month | Continuous screen monitoring, unlimited vision |

> [!TIP]
> **Groq is completely free** for the text brain and Whisper voice transcription. The only thing that costs money is **Gemini Vision** if you exceed the free tier. For normal usage (asking Jarvis to see your screen a few times a day), it will remain **completely free**.

---

## Recommended Implementation Order

| Priority | Feature | Time | Why First? |
|---|---|---|---|
| 1 | Long-Term Memory | ~1 hr | Highest impact, easiest to build |
| 2 | Scheduled Reminders | ~2 hrs | Natural extension of existing tasks |
| 3 | Camera Access | ~1 hr | Easy win, reuses existing vision code |
| 4 | Voice Recognition | ~5 hrs | Cool but complex, needs voice samples |
| 5 | Continuous Screen Awareness | ~3 hrs | Needs paid tier to be practical |

**Total estimated time: ~12 hours of development**

---

## Open Questions

> [!IMPORTANT]
> 1. Which features would you like me to start building first?
> 2. Are you okay enabling Google Cloud billing (~₹50-100/month) for heavier vision usage, or do you want to stay strictly free?
> 3. For voice recognition — how many people should Jarvis recognize? Just you, or multiple people?
