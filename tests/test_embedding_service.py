from __future__ import annotations

import unittest

from fastapi import HTTPException

from api.embedding_service import EmbeddingRequest, app, embeddings


class FakeEmbedder:
    model = "test-embedding-model"

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[float(index), 1.0] for index, _ in enumerate(texts)]


class EmbeddingServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        app.state.model = "test-embedding-model"
        app.state.embedder = FakeEmbedder()

    def test_returns_openai_compatible_ordered_vectors(self) -> None:
        result = embeddings(EmbeddingRequest(model="test-embedding-model", input=["五行", "月令"]))
        self.assertEqual("test-embedding-model", result["model"])
        self.assertEqual([0, 1], [item["index"] for item in result["data"]])
        self.assertEqual([[0.0, 1.0], [1.0, 1.0]], [item["embedding"] for item in result["data"]])

    def test_rejects_a_different_model_name(self) -> None:
        with self.assertRaises(HTTPException) as raised:
            embeddings(EmbeddingRequest(model="other-model", input="五行"))
        self.assertEqual(400, raised.exception.status_code)


if __name__ == "__main__":
    unittest.main()
