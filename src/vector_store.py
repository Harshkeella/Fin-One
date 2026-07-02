import chromadb
from chromadb.utils import embedding_functions
import hashlib
import json
import math
import os
import re
import pandas as pd

CHROMA_DB_PATH = "./chroma_db"
COLLECTION_NAME = "bank_transactions"
VECTOR_STATE_PATH = os.path.join(CHROMA_DB_PATH, "vector_state.json")
EMBEDDING_MODE = os.getenv("BANK_CHATBOT_EMBEDDING_MODE", "fast").strip().lower()


class FastHashEmbeddingFunction:
    """Small local embedding function optimized for structured transaction text."""

    def __init__(self, dimensions: int = 384):
        self.dimensions = dimensions

    def __call__(self, input):
        return [self._embed(text) for text in input]

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        tokens = re_tokens(str(text).lower())
        features = tokens + [f"{a}_{b}" for a, b in zip(tokens, tokens[1:])]

        for feature in features:
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            raw = int.from_bytes(digest, "little", signed=False)
            index = raw % self.dimensions
            sign = 1.0 if (raw >> 8) & 1 else -1.0
            vector[index] += sign

        norm = math.sqrt(sum(value * value for value in vector))
        if norm:
            vector = [value / norm for value in vector]
        return vector


def re_tokens(text: str) -> list[str]:
    return [
        token
        for token in re.findall(r"[a-z0-9]+", text)
        if len(token) > 1
    ]

def get_chroma_client():
    """Creates or connects to a local ChromaDB database."""
    client = chromadb.PersistentClient(path=CHROMA_DB_PATH)
    return client


def get_embedding_function():
    """
    Uses fast local embeddings by default for responsive statement processing.
    Set BANK_CHATBOT_EMBEDDING_MODE=default to use ChromaDB's default model.
    """
    if EMBEDDING_MODE == "default":
        return embedding_functions.DefaultEmbeddingFunction()
    if EMBEDDING_MODE != "fast":
        print(f"Unknown BANK_CHATBOT_EMBEDDING_MODE={EMBEDDING_MODE!r}; using fast mode.")
    return FastHashEmbeddingFunction()


def _chunks_fingerprint(text_chunks: list[str]) -> str:
    digest = hashlib.sha256()
    for chunk in text_chunks:
        digest.update(chunk.encode("utf-8", errors="ignore"))
        digest.update(b"\0")
    return digest.hexdigest()


def _load_vector_state() -> dict:
    try:
        with open(VECTOR_STATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_vector_state(state: dict):
    os.makedirs(CHROMA_DB_PATH, exist_ok=True)
    with open(VECTOR_STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


def reset_vector_store():
    """Clear stored transaction vectors and fingerprint state."""
    client = get_chroma_client()
    try:
        client.delete_collection(COLLECTION_NAME)
        print("Cleared transaction collection from ChromaDB.")
    except Exception:
        pass

    try:
        os.remove(VECTOR_STATE_PATH)
    except FileNotFoundError:
        pass


def _clean_metadata_value(value):
    if pd.isna(value):
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def build_transaction_metadata(df: pd.DataFrame | None) -> list[dict]:
    if df is None or df.empty:
        return []

    metadata_cols = [
        "clean_date", "clean_description", "unified_amount", "clean_balance",
        "clean_debit", "clean_credit", "category", "txn_type", "month", "year",
        "is_high_value", "rolling_7d_spend", "cumulative_amount", "_source_file",
    ]
    cols = [c for c in metadata_cols if c in df.columns]

    metadatas = []
    for _, row in df[cols].iterrows():
        item = {}
        for col in cols:
            value = _clean_metadata_value(row[col])
            if value is not None:
                item[col] = value
        metadatas.append(item)
    return metadatas


def store_transactions(
    text_chunks: list[str],
    processed_df: pd.DataFrame | None = None,
    fingerprint: str | None = None,
    force: bool = False,
) -> bool:
    """
    Takes all transaction text chunks and stores them in ChromaDB.
    """
    if not text_chunks:
        print("No text chunks to store.")
        return False

    source_fingerprint = fingerprint
    content_fingerprint = _chunks_fingerprint(text_chunks)
    fingerprint = fingerprint or content_fingerprint
    print("Connecting to ChromaDB...")
    client = get_chroma_client()
    ef = get_embedding_function()
    expected_count = len(text_chunks)
    state = _load_vector_state()

    try:
        existing = client.get_collection(name=COLLECTION_NAME)
        existing_count = existing.count()
        if (
            not force
            and state.get("fingerprint") == fingerprint
            and state.get("content_fingerprint") == content_fingerprint
            and state.get("embedding_mode") == EMBEDDING_MODE
            and state.get("count") == expected_count
            and existing_count == expected_count
        ):
            print(f"Vector store already up to date ({expected_count} transactions).")
            return False
    except Exception:
        existing = None

    # Delete old collection if it exists. get_collection can fail when the
    # embedding function changes, so delete by name defensively before rebuild.
    try:
        client.delete_collection(COLLECTION_NAME)
        print("Cleared old data from ChromaDB.")
    except Exception:
        pass

    # Create new collection with embedding function built in
    collection = client.create_collection(
        name=COLLECTION_NAME,
        embedding_function=ef,
        metadata={"hnsw:space": "cosine", "embedding_mode": EMBEDDING_MODE}
    )

    metadatas = build_transaction_metadata(processed_df)
    if len(metadatas) != len(text_chunks):
        metadatas = None

    # Larger batches avoid repeated embedding overhead while staying memory-safe.
    print(f"Storing {len(text_chunks)} transactions...")
    batch_size = 512
    for i in range(0, len(text_chunks), batch_size):
        batch = text_chunks[i:i + batch_size]
        ids = [f"txn_{i + j}" for j in range(len(batch))]
        kwargs = {"documents": batch, "ids": ids}
        if metadatas is not None:
            kwargs["metadatas"] = metadatas[i:i + batch_size]
        collection.add(**kwargs)
        print(f"  Stored {min(i + batch_size, len(text_chunks))}/{len(text_chunks)}")

    _save_vector_state({
        "fingerprint": fingerprint,
        "source_fingerprint": source_fingerprint,
        "content_fingerprint": content_fingerprint,
        "embedding_mode": EMBEDDING_MODE,
        "count": expected_count,
    })
    print(f"\nSuccessfully stored {len(text_chunks)} transactions!")
    print(f"Database saved at: {os.path.abspath(CHROMA_DB_PATH)}")
    return True


def search_transactions(query: str, n_results: int = 10) -> list[str]:
    """
    Finds the most relevant transactions for a given question.
    """
    client = get_chroma_client()
    ef = get_embedding_function()

    try:
        collection = client.get_collection(name=COLLECTION_NAME)
    except Exception:
        print("No database found. Please process your bank statements first.")
        return []

    count = collection.count()
    if count == 0:
        return []

    results = collection.query(
        query_embeddings=ef([query]),
        n_results=min(n_results, count),
    )

    documents = results.get("documents", [[]])[0]
    return documents


def get_all_transactions() -> list[str]:
    """Returns ALL transactions stored in the database."""
    client = get_chroma_client()
    try:
        collection = client.get_collection(name=COLLECTION_NAME)
        results = collection.get()
        return results.get("documents", [])
    except Exception:
        return []


def get_all_transaction_records() -> list[dict]:
    """Returns transaction documents with structured metadata for analytics."""
    client = get_chroma_client()
    try:
        collection = client.get_collection(name=COLLECTION_NAME)
        results = collection.get(include=["documents", "metadatas"])
    except Exception:
        return []

    docs = results.get("documents", [])
    metadatas = results.get("metadatas", [])
    return [
        {"raw": doc, **(meta or {})}
        for doc, meta in zip(docs, metadatas)
    ]


if __name__ == "__main__":
    sample_chunks = [
        "2024-01-15 | Swiggy Food Delivery | -450.00",
        "2024-01-16 | Salary Credit | +85000.00",
        "2024-01-17 | Electricity Bill | -2300.00",
        "2024-01-18 | Amazon Purchase | -1200.00",
        "2024-01-19 | Netflix Subscription | -649.00",
    ]
    store_transactions(sample_chunks)
    results = search_transactions("food expenses")
    print("\nSearch results for 'food expenses':")
    for r in results:
        print(f"  {r}")
