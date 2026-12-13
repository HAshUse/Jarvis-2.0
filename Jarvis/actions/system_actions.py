from AppOpener import open as appopen, close as appclose
from utils.voice import speak

def open_application(app_name):
    """
    Opens the specified application using AppOpener.
    """
    speak(f"Opening {app_name} for you.")
    try:
        appopen(app_name, match_closest=True)
        return "" # Already spoken
    except Exception as e:
        speak(f"I ran into an issue finding the app {app_name}.")
        return ""

def close_application(app_name):
    """
    Closes the specified application using AppOpener.
    """
    speak(f"Closing {app_name}.")
    try:
        appclose(app_name, match_closest=True)
        return ""
    except Exception as e:
        speak(f"I couldn't close {app_name}.")
        return ""

import io
import contextlib
import sys
import threading
import tkinter as tk
from tkinter import messagebox
import shutil
import os

def restart_jarvis():
    """
    Restarts the Jarvis process cleanly.
    """
    from utils.voice import speak
    speak("Rebooting my systems now. I will be back online in a moment.")
    os.execv(sys.executable, ['python'] + sys.argv)

def execute_dynamic_action(code_string):
    """
    Executes a dynamic python script securely and captures its stdout.
    Implements a 10-second timeout, popup confirmation for destructive actions, and backup creation.
    """
    # 1. Check for destructive actions and prompt GUI
    dangerous_keywords = ["os.remove", "shutil.rmtree", "os.unlink", "os.rmdir", "del "]
    if any(keyword in code_string for keyword in dangerous_keywords):
        root = tk.Tk()
        root.withdraw()
        root.attributes('-topmost', True)
        result = messagebox.askyesno("Jarvis Security Alert", "Jarvis wants to execute a destructive action (like deleting a file).\n\nAre you sure you want to allow this?\n\nCode:\n" + code_string)
        root.destroy()
        if not result:
            return "Action blocked by user."

    # 2. Backup System for Self-Modification
    if "main.py" in code_string or "intent_parser.py" in code_string:
        try:
            base_dir = "C:/Users/Bhaskar/Documents/Jarvis"
            if os.path.exists(f"{base_dir}/main.py"):
                shutil.copy2(f"{base_dir}/main.py", f"{base_dir}/main_backup.py")
            if os.path.exists(f"{base_dir}/intent_parser.py"):
                shutil.copy2(f"{base_dir}/intent_parser.py", f"{base_dir}/intent_parser_backup.py")
        except Exception as e:
            print(f"Failed to create backup: {e}")

    f = io.StringIO()
    exception_caught = []
    
    # Define a sandbox dictionary so execution doesn't pollute global scope, but inject restart_jarvis
    sandbox = {"restart_jarvis": restart_jarvis, "os": os, "sys": sys, "shutil": shutil}
    
    def run_exec():
        try:
            with contextlib.redirect_stdout(f):
                exec(code_string, sandbox)
        except Exception as e:
            exception_caught.append(e)

    # 3. Timeout Protection (10 seconds)
    thread = threading.Thread(target=run_exec)
    thread.start()
    thread.join(timeout=10.0)
    
    if thread.is_alive():
        return "Action blocked. The script took longer than 10 seconds and was terminated to prevent infinite loops."
        
    if exception_caught:
        return f"I encountered an error executing the dynamic task: {exception_caught[0]}"
        
    output = f.getvalue()
    if not output.strip():
        return "Task completed successfully."
    
    # Limit output length so Jarvis doesn't talk forever on large outputs
    out_str = output.strip()
    if len(out_str) > 300:
        out_str = out_str[:300] + "... and so on."
        
    return f"Task completed. The result is: {out_str}"
