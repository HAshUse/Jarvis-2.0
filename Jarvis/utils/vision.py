import os
import pyautogui
from PIL import Image
import io

def analyze_screen(prompt):
    """
    Takes a screenshot and sends it to Gemini along with the prompt.
    Uses the new google.genai SDK.
    """
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return "I don't have a Gemini API key configured to see the screen."
        
    try:
        from google import genai
        client = genai.Client(api_key=api_key)
        
        # Grab screenshot
        screenshot = pyautogui.screenshot()
        
        # Compress to JPEG bytes for faster upload
        buffer = io.BytesIO()
        screenshot.save(buffer, format="JPEG", quality=60)
        buffer.seek(0)
        
        # Upload the image bytes
        image_part = genai.types.Part.from_bytes(
            data=buffer.read(),
            mime_type="image/jpeg"
        )
        
        # Generate content with vision
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=[prompt, image_part]
        )
        
        return response.text.strip()
    except Exception as e:
        print(f"Vision API Error: {e}")
        return "I encountered an error while trying to analyze the screen."
