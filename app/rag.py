
"""RAG document ingestion, chunking, retrieval, and answer generation."""

import glob
import logging
import os
import re
from dataclasses import dataclass
from typing import List, Tuple

from pypdf import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

LOGGER = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = (".md", ".txt", ".pdf")


@dataclass
class Chunk:
    source: str
    text: str


def extract_pdf_text(path: str) -> str:
    """Extract selectable text from every page of a PDF file."""
    reader = PdfReader(path)

    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:
            raise ValueError(
                f"PDF is encrypted and cannot be opened: {path}"
            ) from exc

    page_text = []

    for page_number, page in enumerate(reader.pages, start=1):
        try:
            page_text.append(page.extract_text() or "")
        except Exception as exc:
            LOGGER.warning(
                "Could not extract page %s from %s: %s",
                page_number, path, exc
            )

    return "\n".join(page_text).strip()


def read_document(path: str) -> str:
    """Read a supported document as UTF-8 text or extract PDF text."""
    extension = os.path.splitext(path)[1].lower()

    if extension == ".pdf":
        return extract_pdf_text(path)

    if extension in (".md", ".txt"):
        with open(path, encoding="utf-8") as file_handle:
            return file_handle.read()

    raise ValueError(f"Unsupported document type: {extension}")


def chunk_text(
    text: str, size: int = 60, overlap: int = 15
) -> List[str]:
    if size < 1 or overlap < 0 or overlap >= size:
        raise ValueError(
            "chunk size must be positive and overlap must be "
            "between 0 and size-1"
        )

    words = text.split()

    if not words:
        return []

    step = size - overlap

    return [
        " ".join(words[i:i + size])
        for i in range(0, len(words), step)
        if words[i:i + size]
    ]


class RAGEngine:

    def __init__(
        self,
        docs_dir: str,
        chunk_size: int = 60,
        overlap: int = 15,
        min_score: float = 0.08,
    ):
        self.docs_dir = docs_dir
        self.chunk_size = chunk_size
        self.overlap = overlap
        self.min_score = min_score
        self.chunks: List[Chunk] = []
        self.vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2)
        )
        self.matrix = None

    def load(self) -> int:
        """Index PDF, Markdown, and text files."""
        new_chunks: List[Chunk] = []
        paths = []

        for extension in SUPPORTED_EXTENSIONS:
            paths.extend(
                glob.glob(
                    os.path.join(self.docs_dir, "*" + extension)
                )
            )
            paths.extend(
                glob.glob(
                    os.path.join(
                        self.docs_dir, "*" + extension.upper()
                    )
                )
            )

        for path in sorted(set(paths)):
            try:
                text = read_document(path)
            except Exception as exc:
                LOGGER.warning(
                    "Skipping unreadable document %s: %s",
                    path, exc
                )
                continue

            if not text.strip():
                LOGGER.warning(
                    "Skipping document with no extractable text: %s",
                    path
                )
                continue

            for piece in chunk_text(
                text, self.chunk_size, self.overlap
            ):
                new_chunks.append(
                    Chunk(os.path.basename(path), piece)
                )

        new_vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2)
        )

        new_matrix = (
            new_vectorizer.fit_transform(
                chunk.text for chunk in new_chunks
            )
            if new_chunks else None
        )

        self.chunks = new_chunks
        self.vectorizer = new_vectorizer
        self.matrix = new_matrix

        return len(self.chunks)

    def retrieve(
        self, query: str, k: int = 3
    ) -> List[Tuple[Chunk, float]]:
        if self.matrix is None or not query.strip() or k < 1:
            return []

        scores = cosine_similarity(
            self.vectorizer.transform([query]),
            self.matrix
        )[0]

        ranked = sorted(
            enumerate(scores),
            key=lambda item: item[1],
            reverse=True
        )[:k]

        return [
            (self.chunks[index], float(score))
            for index, score in ranked
        ]

    def generate(
        self, query: str, hits: List[Tuple[Chunk, float]]
    ) -> str:
        context = "\n\n".join(
            chunk.text for chunk, _ in hits
        )

        if not context.strip():
            return "I don't know based on the indexed documents."

        if os.getenv("ANTHROPIC_API_KEY"):
            try:
                import anthropic

                client = anthropic.Anthropic()

                message = client.messages.create(
                    model=os.getenv(
                        "LLM_MODEL", "claude-sonnet-4-6"
                    ),
                    max_tokens=400,
                    system=(
                        "Answer ONLY from the provided context. "
                        "If the context is insufficient, say you don't know."
                    ),
                    messages=[
                        {
                            "role": "user",
                            "content": (
                                f"Context:\n{context}\n\n"
                                f"Question: {query}"
                            ),
                        }
                    ],
                )

                return message.content[0].text

            except Exception as exc:
                LOGGER.warning(
                    "LLM generation failed; using extractive fallback: %s",
                    exc
                )

        sentences = [
            sentence.strip()
            for sentence in re.split(
                r"(?<=[.!?])\s+", context
            )
            if sentence.strip()
        ]

        if not sentences:
            return context[:500]

        vectorizer = TfidfVectorizer(stop_words="english")

        try:
            matrix = vectorizer.fit_transform(
                sentences + [query]
            )
            similarities = cosine_similarity(
                matrix[-1], matrix[:-1]
            )[0]

            return sentences[int(similarities.argmax())]

        except ValueError:
            return sentences[0]

    def answer(self, query: str, k: int = 3) -> dict:
        hits = self.retrieve(query, k)
        top = hits[0][1] if hits else 0.0

        if not hits or top < self.min_score:
            return {
                "answer": "I don't know based on the indexed documents.",
                "sources": [],
                "top_score": top,
                "answered": False,
            }

        return {
            "answer": self.generate(query, hits),
            "sources": [
                {
                    "source": chunk.source,
                    "score": round(score, 3),
                    "snippet": chunk.text[:160],
                }
                for chunk, score in hits
            ],
            "top_score": top,
            "answered": True,
        }
