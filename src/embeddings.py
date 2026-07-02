# embeddings.py
# This file is kept for compatibility.
# Embeddings are now handled directly inside vector_store.py
# using ChromaDB's built-in DefaultEmbeddingFunction.
# This avoids separate HuggingFace downloads and timeout issues.

from chromadb.utils import embedding_functions

def get_embedding_function():
    """Returns ChromaDB's default embedding function."""
    return embedding_functions.DefaultEmbeddingFunction()


def create_embeddings(texts: list[str]) -> list:
    """Creates embeddings using ChromaDB's built-in function."""
    ef = get_embedding_function()
    embeddings = ef(texts)
    return embeddings


if __name__ == "__main__":
    sample_texts = [
        "2024-01-15 | Swiggy Food Delivery | -450.00",
        "2024-01-16 | Salary Credit | +85000.00",
    ]
    embeddings = create_embeddings(sample_texts)
    print(f"Created {len(embeddings)} embeddings successfully!")
    print(f"Embedding size: {len(embeddings[0])}")