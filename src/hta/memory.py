"""Skill notes in Chroma. The notes are procedures, not the object map."""

from __future__ import annotations

import hashlib
import math
import re

import chromadb

TOKEN = re.compile(r"[a-z0-9]+")

SKILLS = [
    "Look before you act. The reply lists the floor, each container, and the doors.",
    "The fridge and the drawer are in the kitchen. The cabinet is in the bedroom. The box is in the hall.",
    "A closed container must be opened before something can be taken out of it or put into it.",
    "You can hold one object. Put it down before taking another.",
    "The hall connects to the kitchen and the bedroom. The kitchen and the bedroom are not connected.",
    "Drop an object on the floor of the room you are in by putting it on floor.",
    "If an action fails, read the observation and choose a different action.",
]


def _embed(text: str, dimensions: int = 384) -> list[float]:
    vector = [0.0] * dimensions
    tokens = TOKEN.findall(text.lower())
    if not tokens:
        return vector
    for token in tokens:
        digest = hashlib.sha256(token.encode()).digest()
        bucket = int.from_bytes(digest[:4], "big") % dimensions
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[bucket] += sign
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


class HashEmbedder(chromadb.EmbeddingFunction):
    def __init__(self) -> None:
        return None

    def __call__(self, input):
        return [_embed(text) for text in input]

    @staticmethod
    def name() -> str:
        return "hash-bow"

    def embed_query(self, input):
        return self([input])[0] if isinstance(input, str) else self(input)


class SkillMemory:
    def __init__(self, path: str | None = None) -> None:
        self.client = chromadb.PersistentClient(path) if path else chromadb.EphemeralClient()
        self.collection = self.client.get_or_create_collection(
            "skills",
            embedding_function=HashEmbedder(),
        )
        if self.collection.count() == 0:
            self.collection.add(
                ids=[f"skill-{index}" for index in range(len(SKILLS))],
                documents=list(SKILLS),
            )

    def query(self, text: str, k: int = 3) -> list[str]:
        count = min(k, self.collection.count())
        if count == 0:
            return []
        found = self.collection.query(query_texts=[text], n_results=count)
        return list(found["documents"][0])
