from dotenv import load_dotenv

# Load environment variables from .env BEFORE other local imports
load_dotenv()

from intent_parser import parse_and_execute
from utils.voice import speak

import sounddevice as sd
import scipy.io.wavfile as wav
import os
import numpy as np

def listen_and_recognize():
    """
    Listens to the microphone dynamically until the user finishes their sentence.
    Uses energy thresholding to detect when speech starts and stops.
    Transcribes audio using Groq Whisper AI.
    """
    fs = 44100  # Sample rate
    
    # VAD parameters
    SILENCE_LIMIT = 0.7  # Decreased silence wait time so it replies almost instantly after you stop talking
    CHUNK_SIZE = 2048
    
    audio_data = []
    started_speaking = False
    silent_chunks = 0
    max_silent_chunks = int((fs / CHUNK_SIZE) * SILENCE_LIMIT)
    
    print("\n[Calibrating ambient background noise...]")
    
    try:
        with sd.InputStream(samplerate=fs, channels=1, dtype='int16') as stream:
            # Calibrate for 0.5 seconds to find the baseline room noise
            import time
            ambient_rms = []
            for _ in range(int((fs / CHUNK_SIZE) * 0.5)):
                chunk, _ = stream.read(CHUNK_SIZE)
                rms = np.sqrt(np.mean(np.square(chunk.astype(np.float32))))
                ambient_rms.append(rms)
                
            baseline_noise = np.median(ambient_rms)
            # Set threshold higher than baseline, but cap it so Jarvis doesn't become deaf
            THRESHOLD = min(2000.0, max(300.0, baseline_noise * 3.0))
            
            print(f"[Microphone is active. Waiting for you to speak...] (Dynamic Threshold: {THRESHOLD:.0f})")
            
            while True:
                chunk, overflowed = stream.read(CHUNK_SIZE)
                # Calculate volume (RMS) to check if someone is speaking
                rms = np.sqrt(np.mean(np.square(chunk.astype(np.float32))))
                
                if rms > THRESHOLD:
                    if not started_speaking:
                        print("--> Recording your sentence...")
                        started_speaking = True
                    silent_chunks = 0
                    
                if started_speaking:
                    audio_data.append(chunk)
                    if rms <= THRESHOLD:
                        silent_chunks += 1
                        
                    if silent_chunks > max_silent_chunks:
                        print("--> Finished speaking. Processing...")
                        break
                        
        if len(audio_data) > 0:
            myrecording = np.concatenate(audio_data, axis=0)
            
            temp_wav = "temp_recording.wav"
            wav.write(temp_wav, fs, myrecording)
            
            from groq import Groq
            client = Groq()
            
            try:
                with open(temp_wav, "rb") as file:
                    transcription = client.audio.transcriptions.create(
                      file=(temp_wav, file.read()),
                      model="whisper-large-v3",
                      language="en",
                      temperature=0.0,
                      prompt="The user is speaking English. Do not hallucinate Japanese, Welsh, or subtitles when there is silence."
                    )
                text = transcription.text
                print(f"User: {text}")
            except Exception as e:
                print(f"Groq Whisper API error: {e}")
                text = None
                
            if os.path.exists(temp_wav):
                try:
                    os.remove(temp_wav)
                except:
                    pass
                
            return text
            
    except Exception as e:
        print(f"Listening error: {e}")
        return None

def wait_for_wake_word():
    import sounddevice as sd
    import numpy as np
    try:
        from openwakeword.model import Model
    except ImportError:
        print("[Error] openwakeword not installed. Please install it.")
        return
        
    import logging
    logging.getLogger("openwakeword").setLevel(logging.ERROR)
    
    if not hasattr(wait_for_wake_word, "owwModel"):
        print("[Initializing Wake Word Model...]")
        wait_for_wake_word.owwModel = Model(wakeword_models=['hey_jarvis'], inference_framework='onnx')
        
    MIC_RATE = 16000
    CHUNK = 1280
    
    print("\n[Listening for 'Hey Jarvis'...] (Say 'Hey Jarvis' to wake me up)")
    with sd.InputStream(samplerate=MIC_RATE, channels=1, dtype='int16') as stream:
        while True:
            audio_chunk, _ = stream.read(CHUNK)
            audio_data = np.frombuffer(audio_chunk, dtype=np.int16)
            prediction = wait_for_wake_word.owwModel.predict(audio_data)
            
            for score in prediction.values():
                if score > 0.5:
                    print("\n--> Wake word detected!")
                    return

def main():
    print("\n" + "="*50)
    print("JARVIS STANDBY MODE ACTIVE")
    print("Say 'Hey Jarvis' to activate Jarvis for this session.")
    print("Press 'ctrl+c' in this terminal to exit.")
    print("="*50 + "\n")
    
    # Wait for the wake word instead of hotkey
    wait_for_wake_word()
    
    while True:
        # Activate Jarvis
        speak("Hello Sir. I am online and ready for action.")
        
        # Start periodic screen monitoring in a background thread (every 5 minutes)
        import threading
        import time as _time
        
        stop_monitor = threading.Event()
        
        def screen_monitor_loop():
            INTERVAL = 5 * 60  # 5 minutes in seconds
            while not stop_monitor.is_set():
                stop_monitor.wait(INTERVAL)
                if stop_monitor.is_set():
                    break
                try:
                    from utils.vision import analyze_screen
                    print("\n[SCREEN MONITOR] Taking periodic screenshot...")
                    result = analyze_screen(
                        "You are a proactive desktop assistant monitoring the user's screen. "
                        "Briefly describe what the user is currently doing on their computer in 1-2 sentences. "
                        "If you see any notifications, errors, popups, or anything that looks important or unusual, mention it. "
                        "If everything looks normal, just say 'Nothing notable on screen.'"
                    )
                    print(f"[SCREEN MONITOR] {result}")
                    if result and "nothing notable" not in result.lower() and "error" not in result.lower():
                        speak(f"Sir, I noticed something on your screen. {result}")
                except Exception as e:
                    print(f"[SCREEN MONITOR] Error: {e}")
        
        monitor_thread = threading.Thread(target=screen_monitor_loop, daemon=True)
        monitor_thread.start()
        print("[Screen monitor active - checking every 5 minutes]")
        
        print("\n" + "="*50)
        print("JARVIS CONTINUOUS LISTENING MODE ACTIVE")
        print("No wake word needed. Just say your command (e.g., 'open Notepad').")
        print("="*50 + "\n")
        
        jarvis_awake = True
        while jarvis_awake:
            command_text = listen_and_recognize()
            
            if command_text:
                text_lower = command_text.lower()
                print(f"DEBUG - Transcribed Text: {text_lower}")
                
                # Unpack the response string and the intent dictionary
                response_string, decision_dict = parse_and_execute(command_text)
                
                if decision_dict.get("intent") == "SLEEP":
                    speak("Going to sleep. Press Control J whenever you need me, sir.")
                    stop_monitor.set()
                    jarvis_awake = False
                elif decision_dict.get("intent") == "DYNAMIC_ACTION":
                    code = decision_dict.get("code", "")
                    from actions.system_actions import execute_dynamic_action
                    result = execute_dynamic_action(code)
                    speak(result)
                elif response_string:
                    speak(response_string)
        
        # Jarvis is now asleep — wait for Wake Word to wake up again
        print("\n" + "="*50)
        print("JARVIS IS SLEEPING")
        print("="*50 + "\n")
        wait_for_wake_word()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        speak("Goodbye!")
