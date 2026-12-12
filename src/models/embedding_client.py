from typing import List


class EmbeddingClient:
    """Generates dense vector embeddings for RAG and semantic memory."""

    def __init__(self, model: str = "text-embedding-3-small", dim: int = 8):
        self.model = model
        self.dim = dim

    async def embed(self, text: str) -> List[float]:
        seed = float(len(text) % 10) / 10.0
        return [round(seed + i * 0.01, 4) for i in range(self.dim)]
