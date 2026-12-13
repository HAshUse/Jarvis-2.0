# Jarvis 2.0

A fast, hands-free Windows AI voice assistant with a HiDPI Arc-Reactor HUD, Gemini native audio speech-to-text, Kokoro British TTS (`bm_george`), screen vision, and local PC/browser automation.

## Features
- **HiDPI Floating HUD (`jarvis_hud.py`)**: Animated Arc-Reactor orb reacting to listening, thinking, working, and speaking states, with transcript feed and text input.
- **Gemini Native Audio + Kokoro TTS (`voice_activator.py`)**: Accurate accent/name recognition with lazy local Faster-Whisper fallback if offline.
- **Natural Intent Router (`_route_intent`)**: Understands multi-step requests (e.g., *"Open Notepad and write a grocery list"*, *"Open Chrome and search for Python"*).
- **Screen Vision**: *"What's on my screen?"*, *"Proofread this"*, *"Guide me"*.
- **WhatsApp Messaging**: Contact-verified sending via screen check (`_verify_whatsapp_send`) so messages never go to the wrong chat.
- **Browser & Google Workspace**: Playwright click/fill/read (`browser_ctrl.py`) and screenshot upload to Google Drive + Google Sheets (`google_workspace.py`).
- **Leon & Open-Interpreter Skills (`jarvis_skills.py`)**: Persistent memory, timers/reminders, to-do list, live weather, site-down check, YouTube video summarizer, and confirmation-gated Python/PowerShell runner.

## Setup
1. Install `uv` and sync the `OpenJarvis` environment:
   ```powershell
   cd OpenJarvis
   uv sync
   ```
2. Create a `.env` file in the root folder (`Jarvis 2.0\.env`) with your Gemini API key:
   ```env
   GEMINI_API_KEY=your_key_here
   ```
3. *(Optional, for Google Drive & Sheets)* Place your Google Cloud OAuth Desktop `credentials.json` in `Jarvis 2.0\credentials.json`.
4. Launch Jarvis:
   ```powershell
   .\jarvis-voice.bat
   ```
   *(Use `.\jarvis-voice.bat --no-gui` for terminal-only mode, or `.\jarvis-say.bat "Hello, sir."` for standalone TTS.)*
