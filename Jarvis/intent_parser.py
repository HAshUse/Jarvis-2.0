import os
import json
import urllib.request
from groq import Groq
from actions.system_actions import open_application, close_application
from actions.web_actions import play_youtube_video, send_whatsapp_message

# Groq Client Initialization
# Assumes GROQ_API_KEY is available in the environment
client = Groq()

# Global memory to store session chat history
chat_memory = []

def get_intent_from_llm(command):
    global chat_memory
    
    system_prompt = """
    You are the brain of a desktop assistant named Jarvis. The user's operating system is WINDOWS. Any system commands must be for Windows.
    Classify the user's command into one of the following intents:
    - OPEN_APP: Opens a desktop application (like Notepad, Calculator)
    - CLOSE_APP: Closes a desktop application
    - OPEN_WEBSITE: Opens a general website in the browser (like YouTube, Google, ChatGPT)
    - PLAY_YOUTUBE: Plays a specific video or song on YouTube
    - SEND_WHATSAPP: Sends a WhatsApp message
    - ADD_TASK: Adds a new task to the user's task list
    - LIST_TASKS: Lists all pending tasks
    - COMPLETE_TASK: Marks a specific task as completed
    - ANALYZE_SCREEN: The user is explicitly asking Jarvis to look at the screen and describe it or find something (e.g., "what is on my screen?", "what am I looking at?", "read the text on my screen"). Do not use this for general conversation.
    - REMEMBER_FACT: The user wants Jarvis to remember a piece of information for later (e.g., "remember that my favorite color is blue").
    - RECALL_FACT: The user is asking Jarvis to recall something it was told to remember (e.g., "what is my favorite color?").
    - LIST_MEMORY: The user wants to see everything Jarvis has been told to remember.
    - SLEEP: The user wants Jarvis to stop listening, go to sleep, or end the conversation (e.g., "stop", "go to sleep", "goodbye", "that's all", "end conversation").
    - ROLLBACK_CODE: The user explicitly asks to rollback, revert, or restore their code from a backup (e.g., "rollback", "revert my code", "undo").
    - DYNAMIC_ACTION: The user requested a computer action that isn't covered above (e.g., getting weather, changing volume, reading/writing files, system commands, web scraping, rewriting your own code). 
    - UNKNOWN: Conversation or request that isn't supported.
    
    Output JSON ONLY in this exact format, with no markdown formatting.
    For OPEN_APP or CLOSE_APP, provide: {"intent": "OPEN_APP", "app_name": "name"}
    For OPEN_WEBSITE, provide: {"intent": "OPEN_WEBSITE", "url": "www.website.com"}
    For PLAY_YOUTUBE, provide: {"intent": "PLAY_YOUTUBE", "query": "search term"}
    For SEND_WHATSAPP, provide: {"intent": "SEND_WHATSAPP", "target": "contact_name", "message": "text"}
    For ADD_TASK, provide: {"intent": "ADD_TASK", "task": "description of the task"}
    For LIST_TASKS, provide: {"intent": "LIST_TASKS"}
    For COMPLETE_TASK, provide: {"intent": "COMPLETE_TASK", "task": "description of the task"}
    For ANALYZE_SCREEN, provide: {"intent": "ANALYZE_SCREEN", "query": "The user's question about the screen"}
    For REMEMBER_FACT, provide: {"intent": "REMEMBER_FACT", "key": "short label", "value": "the information to remember"}
    For RECALL_FACT, provide: {"intent": "RECALL_FACT", "key": "what to look up"}
    For LIST_MEMORY, provide: {"intent": "LIST_MEMORY"}
    For SLEEP, provide: {"intent": "SLEEP"}
    For ROLLBACK_CODE, provide: {"intent": "ROLLBACK_CODE"}
    
    For DYNAMIC_ACTION, write a self-contained Python script to solve the user's request. 
    SELF-AWARENESS: You reside in 'C:/Users/Bhaskar/Documents/Jarvis'. Your main loop is 'main.py' and your brain is 'intent_parser.py'. If asked to modify your own code or add a feature, you MUST use DYNAMIC_ACTION. Write a script that uses standard python file I/O to open the relevant file, modify its contents, and save it. At the end of the script, call `restart_jarvis()` which is available in your sandbox. 
    IMPORTANT SAFETY RULE: You are STRICTLY FORBIDDEN from generating code that deletes files, removes directories, uninstalls apps, or formats systems. If the user asks for a destructive action, DO NOT use DYNAMIC_ACTION. Instead, output an UNKNOWN intent with a refusal message (e.g., {"intent": "UNKNOWN", "response": "I am not allowed to delete files or apps."}).
    Format: {"intent": "DYNAMIC_ACTION", "code": "import os\\nos.system('echo Hello')"}
    Ensure your generated python code is correctly formatted. CRITICAL: For Windows file paths, you MUST use forward slashes (e.g., C:/Windows/Temp) instead of backslashes to prevent unterminated string literal crashes.
    
    For UNKNOWN, provide: {"intent": "UNKNOWN", "response": "a conversational reply"}
    
    Remember the conversation context.
    """
    
    # Inject long-term memory into the prompt so Jarvis "knows" stored facts
    from actions.memory_actions import get_memory_context
    memory_context = get_memory_context()
    if memory_context:
        full_prompt = system_prompt + "\n\n" + memory_context
    else:
        full_prompt = system_prompt
    
    messages = [{"role": "system", "content": full_prompt}]
    messages.extend(chat_memory)
    messages.append({"role": "user", "content": command})
    
    try:
        llm_provider = os.getenv("LLM_PROVIDER", "ollama").lower()
        
        if llm_provider == "ollama":
            print("[INFO] Using Local Ollama Model")
            url = "http://localhost:11434/api/chat"
            data = {
                "model": os.getenv("OLLAMA_MODEL", "mistral:latest"),
                "messages": messages,
                "stream": False,
                "format": "json",
                "options": {"temperature": 0}
            }
            req = urllib.request.Request(url, data=json.dumps(data).encode('utf-8'), headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(req) as response:
                result = json.loads(response.read().decode('utf-8'))
                raw_response = result['message']['content']
        else:
            print("[INFO] Using Groq API")
            chat_completion = client.chat.completions.create(
                messages=messages,
                model="llama-3.1-8b-instant",
                temperature=0,
                response_format={"type": "json_object"},
            )
            raw_response = chat_completion.choices[0].message.content
        
        # Save memory
        chat_memory.append({"role": "user", "content": command})
        chat_memory.append({"role": "assistant", "content": raw_response})
        
        # Keep only the last 10 turns (20 messages) to save tokens
        if len(chat_memory) > 20:
            chat_memory = chat_memory[-20:]
            
        return json.loads(raw_response)
    except Exception as e:
        print(f"LLM Error: {e}")
        return {"intent": "UNKNOWN", "response": "I encountered a brain error."}

def parse_and_execute(command):
    """
    Parses natural language commands using an LLM and routes them to the appropriate action.
    Returns a tuple: (response_text, intent_dictionary)
    """
    from actions.web_actions import open_website
    from utils.voice import speak
    from actions.task_actions import add_task, list_tasks, complete_task
    
    decision = get_intent_from_llm(command)
    intent = decision.get("intent", "UNKNOWN")
    print(f"LLM Intent Decision: {decision}")

    if intent == "OPEN_APP":
        return open_application(decision.get("app_name", "")), decision
    elif intent == "CLOSE_APP":
        return close_application(decision.get("app_name", "")), decision
    elif intent == "OPEN_WEBSITE":
        return open_website(decision.get("url", "")), decision
    elif intent == "PLAY_YOUTUBE":
        return play_youtube_video(decision.get("query", "")), decision
    elif intent == "SEND_WHATSAPP":
        return send_whatsapp_message(decision.get("target", ""), decision.get("message", "")), decision
    elif intent == "ADD_TASK":
        return add_task(decision.get("task", "")), decision
    elif intent == "LIST_TASKS":
        return list_tasks(), decision
    elif intent == "COMPLETE_TASK":
        return complete_task(decision.get("task", "")), decision
    elif intent == "ANALYZE_SCREEN":
        from utils.vision import analyze_screen
        return analyze_screen(decision.get("query", "What is on my screen?")), decision
    elif intent == "REMEMBER_FACT":
        from actions.memory_actions import remember_fact
        return remember_fact(decision.get("key", ""), decision.get("value", "")), decision
    elif intent == "RECALL_FACT":
        from actions.memory_actions import recall_fact
        return recall_fact(decision.get("key", "")), decision
    elif intent == "LIST_MEMORY":
        from actions.memory_actions import list_memory
        return list_memory(), decision
    elif intent == "ROLLBACK_CODE":
        import shutil
        import os
        base_dir = "C:/Users/Bhaskar/Documents/Jarvis"
        response = ""
        if os.path.exists(f"{base_dir}/main_backup.py"):
            shutil.copy2(f"{base_dir}/main_backup.py", f"{base_dir}/main.py")
            response += "Rolled back main.py. "
        if os.path.exists(f"{base_dir}/intent_parser_backup.py"):
            shutil.copy2(f"{base_dir}/intent_parser_backup.py", f"{base_dir}/intent_parser.py")
            response += "Rolled back intent_parser.py. "
        
        if not response:
            return "No backups found.", decision
        
        from actions.system_actions import restart_jarvis
        restart_jarvis()
        return response, decision
    elif intent == "DYNAMIC_ACTION":
        # DYNAMIC_ACTION execution is handled in main.py to allow for the 2-step confirmation loop
        return "", decision
    else:
        # Chat conversational fallback
        return decision.get("response", "I didn't understand that command."), decision

