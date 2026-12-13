import asyncio
import edge_tts
import pygame
import os
import uuid

# Initialize pygame mixer for audio playback
try:
    pygame.mixer.init()
except Exception as e:
    print(f"Failed to initialize audio mixer: {e}")

def speak(text):
    """
    Synthesizes text to speech using Microsoft Neural voices (edge-tts).
    """
    print(f"Jarvis: {text}")
    
    # "en-US-AnaNeural" is a high-quality, young female voice (anime-like tone).
    voice = "en-US-AnaNeural"
    
    # You can change the speed here (e.g., "+20%" for faster, "-10%" for slower)
    speech_speed = "+20%"
    
    # Use a unique filename so if a previous playback was interrupted and locked, we don't crash.
    output_file = f"jarvis_voice_{uuid.uuid4().hex[:8]}.mp3"
    
    async def _generate():
        try:
            communicate = edge_tts.Communicate(text, voice, rate=speech_speed)
            await communicate.save(output_file)
        except Exception as e:
            print(f"Voice generation failed: {e}")

    try:
        # Generate the audio file
        asyncio.run(_generate())
        
        # Play the generated audio file
        if os.path.exists(output_file):
            pygame.mixer.music.load(output_file)
            pygame.mixer.music.play()
            
            # Wait for the audio to finish playing so we don't cut her off
            while pygame.mixer.music.get_busy():
                pygame.time.Clock().tick(10)
                
            # Unload memory
            pygame.mixer.music.unload()
            
            # Try to safely delete the temporary file after playback
            try:
                os.remove(output_file)
            except Exception:
                pass
            
    except Exception as e:
        print(f"TTS Audio Error: {e}")
