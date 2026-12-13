import os
import json

TASKS_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'tasks.json')

def load_tasks():
    if not os.path.exists(TASKS_FILE):
        return []
    try:
        with open(TASKS_FILE, 'r') as f:
            return json.load(f)
    except json.JSONDecodeError:
        return []

def save_tasks(tasks):
    with open(TASKS_FILE, 'w') as f:
        json.dump(tasks, f, indent=4)

def add_task(task_description):
    tasks = load_tasks()
    task_id = 1 if not tasks else max(t.get('id', 0) for t in tasks) + 1
    new_task = {
        "id": task_id,
        "task": task_description,
        "status": "pending"
    }
    tasks.append(new_task)
    save_tasks(tasks)
    return f"Task added: {task_description}"

def list_tasks():
    tasks = load_tasks()
    pending_tasks = [t['task'] for t in tasks if t.get('status') == 'pending']
    
    if not pending_tasks:
        return "You have no pending tasks."
    
    if len(pending_tasks) == 1:
        return f"You have 1 pending task: {pending_tasks[0]}"
        
    task_str = ", ".join(pending_tasks[:-1]) + ", and " + pending_tasks[-1]
    return f"You have {len(pending_tasks)} pending tasks: {task_str}"

def complete_task(task_description):
    tasks = load_tasks()
    found = False
    matched_task = ""
    for task in tasks:
        if task.get('status') == 'pending' and task_description.lower() in task['task'].lower():
            task['status'] = 'completed'
            found = True
            matched_task = task['task']
            break
            
    if found:
        save_tasks(tasks)
        return f"Marked task as completed: {matched_task}"
    else:
        return f"Could not find a pending task matching: {task_description}"
