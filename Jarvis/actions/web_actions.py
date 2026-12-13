import pywhatkit
import pyautogui
import time
from datetime import datetime, timedelta
from utils.voice import speak
import json
import os
import webbrowser
import urllib.parse

def play_youtube_video(query):
    """
    Searches for the query on YouTube and opens the browser.
    """
    speak(f"Playing {query} on YouTube.")
    try:
        # Bypassing pywhatkit.playonyt to avoid web scraping bugs
        query_encoded = urllib.parse.quote(query)
        webbrowser.open(f"https://www.youtube.com/results?search_query={query_encoded}")
        return ""
    except Exception as e:
        speak("I encountered an error trying to play the video.")
        return ""

def open_website(url):
    """
    Opens a generic website in the default browser.
    """
    speak(f"Opening {url} for you.")
    try:
        # Ensure url has http format
        if not url.startswith("http"):
            url = "https://" + url
        webbrowser.open(url)
        return ""
    except Exception as e:
        speak("I failed to open the website.")
        return ""

def send_whatsapp_message(target, message, delay_minutes=2):
    """
    Sends a WhatsApp message via WhatsApp Desktop by searching for the contact name.
    """
    speak(f"Preparing to send a WhatsApp message to {target}.")

    try:
        # Launch the installed WhatsApp Desktop application.
        os.startfile("whatsapp://")
        
        # Wait for the app to open and become active
        print("[Waiting for WhatsApp to initialize...]")
        time.sleep(8) # Increased from 6
        
        # Press Esc a few times to clear any existing chats or popups
        pyautogui.press('esc', presses=2, interval=0.5)
        time.sleep(1)
        
        # Use Ctrl+N to open 'New Chat' / Search
        pyautogui.hotkey('ctrl', 'n')
        time.sleep(2) # Increased from 1.5
        
        # Type the target's name
        print(f"[Searching for contact: {target}]")
        pyautogui.write(target, interval=0.1) # Slower typing for reliability
        
        # Wait for search results to populate
        time.sleep(3.5) # Increased from 2.5
        
        from utils.vision import analyze_screen
        print("[Verifying contact existence via Gemini Vision...]")
        vision_result = analyze_screen("Look at the WhatsApp search results. Is there a message saying 'No chats, contacts or messages found' or 'No results'? Answer ONLY with YES or NO. If you see contact names, answer NO.")
        
        print(f"[Vision Check Result: {vision_result}]")
        if "yes" in vision_result.lower() and "no" not in vision_result.lower():
            speak(f"No contact found for {target}. I'm aborting the message to avoid sending it to the wrong person.")
            return ""
            
        # Select the contact: Try Down arrow first (common for search lists), then Enter
        print("[Selecting contact...]")
        pyautogui.press('down')
        time.sleep(0.5)
        pyautogui.press('enter')
        
        # Fallback: User mentioned 2 tabs works on their setup, so we'll try that too 
        # to ensure the focus definitely moves to the name.
        time.sleep(0.5)
        pyautogui.press('tab', presses=2, interval=0.3)
        pyautogui.press('enter')
        
        # Wait longer for the chat window to fully load and focus
        print("[Waiting for chat window to load...]")
        time.sleep(4) # Increased from 3
        
        # Type the message
        print(f"[Typing message...]")
        pyautogui.write(message, interval=0.03)
        time.sleep(1.0) # Wait a bit before hitting enter
        
        # Press enter to send
        pyautogui.press('enter')
        
        speak("Message sent successfully, sir.")
        return ""
    except Exception as e:
        speak("I failed to dispatch the WhatsApp message.")
        return ""
