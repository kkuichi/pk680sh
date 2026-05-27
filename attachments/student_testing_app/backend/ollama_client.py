import os
from urllib.parse import urlparse

import requests

DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
# [pk680sh] Lokálny endpoint Ollama, ktorý backend používa pre AI chat a nápovedy.
OLLAMA_BASE_URL = (os.getenv("OLLAMA_BASE_URL") or DEFAULT_OLLAMA_BASE_URL).strip().rstrip("/")

if not urlparse(OLLAMA_BASE_URL).scheme:
    raise ValueError(
        "OLLAMA_BASE_URL must include a URL scheme, for example "
        f"{DEFAULT_OLLAMA_BASE_URL}"
    )

def query_ollama(model, messages, temperature=0.2):
    # [pk680sh] Požiadavka sa posiela bez streamovania, aby Flask vrátil frontendu jednu celú odpoveď.
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {
            "temperature": temperature,
            "top_p": 0.95,
            "num_predict": 500
        }
    }

    r = requests.post(f"{OLLAMA_BASE_URL}/api/chat", json=payload, timeout=120)
    r.raise_for_status()
    return r.json()["message"]["content"]
