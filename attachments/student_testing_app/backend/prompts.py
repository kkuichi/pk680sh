from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

def load_rules():
    # [pk680sh] Spoločné pravidlá správania AI sú mimo Python kódu, aby sa dali upravovať ako prompt text.
    rules_path = BASE_DIR / "rules.md"
    return rules_path.read_text(encoding="utf-8")

def build_messages(task, student_input, history=None):
    # [pk680sh] Ollama očakáva správy vo forme chatu: systémové pravidlá, voliteľná história a aktuálna úloha.
    messages = [
        {
            "role": "system",
            "content": load_rules()
        },
        {
            "role": "user",
            "content": f"""
Task given to the student:
{task}

Student's input:
{student_input}
"""
        }
    ]

    if history:
        # [pk680sh] História chatu sa vloží pred najnovšiu správu, aby asistent nadviazal na rovnakú reláciu.
        messages = messages[:-1] + history + messages[-1:]

    return messages
