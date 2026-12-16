"""RAG over the refund policy.

Default retriever: BM25 keyword search (no extra API key). For semantic search
set REFUND_AGENT_EMBEDDINGS=hf (needs `pip install langchain-huggingface
sentence-transformers`), or swap in any LangChain embeddings + vector store
(Voyage, pgvector, Chroma, ...). Everything else in the app only calls search_policy().
"""
import os
import re
from functools import lru_cache

from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter
from rank_bm25 import BM25Okapi

from .config import POLICY_FILE

_STOP = {"a", "an", "the", "is", "are", "of", "to", "and", "or", "for", "in", "on", "my", "i", "it", "be", "can"}


def _tokens(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if w in _STOP:
            continue
        for suffix in ("ive", "ing", "ed", "s"):  # tiny stemmer: defective->defect, items->item
            if w.endswith(suffix) and len(w) - len(suffix) >= 4:
                w = w[: -len(suffix)]
                break
        out.append(w)
    return out


def load_policy_chunks() -> list[Document]:
    splitter = MarkdownHeaderTextSplitter(headers_to_split_on=[("#", "doc"), ("##", "section")])
    docs = splitter.split_text(POLICY_FILE.read_text())
    for d in docs:
        d.metadata["source"] = POLICY_FILE.name
        d.page_content = f"[{d.metadata.get('section', '')}] {d.page_content}"
    return docs


class BM25PolicyRetriever:
    def __init__(self, docs: list[Document], k: int):
        self.docs, self.k = docs, k
        self.bm25 = BM25Okapi([_tokens(d.page_content) for d in docs])

    def invoke(self, query: str) -> list[Document]:
        scores = self.bm25.get_scores(_tokens(query))
        ranked = sorted(zip(scores, self.docs), key=lambda x: -x[0])
        return [d for s, d in ranked[: self.k] if s > 0] or [d for _, d in ranked[: self.k]]


@lru_cache(maxsize=1)
def get_retriever(k: int = 3):
    docs = load_policy_chunks()
    if os.getenv("REFUND_AGENT_EMBEDDINGS") == "hf":
        from langchain_core.vectorstores import InMemoryVectorStore
        from langchain_huggingface import HuggingFaceEmbeddings

        store = InMemoryVectorStore.from_documents(
            docs, HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")
        )
        return store.as_retriever(search_kwargs={"k": k})
    return BM25PolicyRetriever(docs, k)


def search_policy(query: str) -> list[Document]:
    return get_retriever().invoke(query)
