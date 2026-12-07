"""Chat clients. Tests pass a scripted client. Live runs use Ollama."""

from __future__ import annotations

import httpx

from hta.config import MODEL, NUM_PREDICT, OLLAMA_URL, TEMPERATURE


class OllamaChat:
    def __init__(self, model: str = MODEL, url: str = OLLAMA_URL) -> None:
        self.model = model
        self.url = url.rstrip("/")

    def complete(self, system: str, user: str) -> str:
        response = httpx.post(
            f"{self.url}/api/chat",
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "stream": False,
                "format": "json",
                "options": {"temperature": TEMPERATURE, "num_predict": NUM_PREDICT},
            },
            timeout=180,
        )
        response.raise_for_status()
        return response.json()["message"]["content"]
