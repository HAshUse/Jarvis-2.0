import os
import json

MEMORY_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'memory.json')

def load_memory():
    if not os.path.exists(MEMORY_FILE):
        return {}
    try:
        with open(MEMORY_FILE, 'r') as f:
            return json.load(f)
    except json.JSONDecodeError:
        return {}

def save_memory(memory):
    with open(MEMORY_FILE, 'w') as f:
        json.dump(memory, f, indent=4)

def remember_fact(key, value):
    """Saves a fact to long-term memory."""
    memory = load_memory()
    memory[key.lower().strip()] = value
    save_memory(memory)
    return f"Got it, I'll remember that {key} is {value}."

def recall_fact(key):
    """Recalls a specific fact from memory."""
    memory = load_memory()
    key_lower = key.lower().strip()
    
    # Try exact match first
    if key_lower in memory:
        return f"{key} is {memory[key_lower]}."
    
    # Try partial match
    for stored_key, stored_value in memory.items():
        if key_lower in stored_key or stored_key in key_lower:
            return f"{stored_key} is {stored_value}."
    
    return f"I don't have anything stored about {key}."

def list_memory():
    """Lists everything Jarvis remembers."""
    memory = load_memory()
    if not memory:
        return "I don't have any saved memories yet."
    
    facts = [f"{k}: {v}" for k, v in memory.items()]
    return "Here's what I remember: " + ", ".join(facts)

def get_memory_context():
    """Returns a formatted string of all memories for injection into the LLM prompt."""
    memory = load_memory()
    if not memory:
        return ""
    
    lines = [f"- {k}: {v}" for k, v in memory.items()]
    return "The following are facts the user has asked you to remember:\n" + "\n".join(lines)
