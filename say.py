"""Speak text out loud using Jarvis's voice."""

import os, sys, warnings
warnings.filterwarnings("ignore")
os.environ.pop("CURL_CA_BUNDLE", None)
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
os.environ["HF_HUB_VERBOSITY"] = "error"
os.environ["HF_HUB_OFFLINE"] = "1"

from rich.console import Console
from openjarvis.core.config import load_config
from openjarvis.cli._voice_chat import VoiceSession, speak

console = Console()

def main():
    text = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else input("Enter text: ").strip()
    if text:
        speak(text, console, VoiceSession(load_config()))

if __name__ == "__main__":
    main()
