from typing import Any, Dict, List
from src.models.embedding_client import EmbeddingClient


class VectorStoreService:
    """Abstraction over Qdrant / ChromaDB / Pinecone vector indexes."""

    def __init__(self):
        self.embedder = EmbeddingClient()
        self.records: List[Dict[str, Any]] = []

    async def upsert(self, doc_id: str, text: str) -> None:
        vec = await self.embedder.embed(text)
        self.records.append({"id": doc_id, "text": text, "vector": vec})

    async def search(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        return self.records[:top_k]
