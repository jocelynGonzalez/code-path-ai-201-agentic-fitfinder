"""Milestone 4 — embed the chunks and make them retrievable.

Pipeline:
  1. Load chunks.jsonl (produced by chunk_documents.py).
  2. Embed each chunk's text with all-MiniLM-L6-v2 (sentence-transformers).
  3. Store vectors + text + metadata in a persistent ChromaDB collection.
  4. retrieve(query, k) embeds the query with the SAME model and returns the
     k nearest chunks by cosine similarity.

Run `python scripts/rag_index.py` to (re)build the index and run a few demo
queries. Import `retrieve` from this module in Milestone 5.
"""

from __future__ import annotations

import json
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent.parent
CHUNKS_FILE = ROOT / "chunks.jsonl"
DB_DIR = ROOT / "chroma_db"          # persistent on disk; already in .gitignore
COLLECTION_NAME = "professors"
MODEL_NAME = "all-MiniLM-L6-v2"
TOP_K = 5                            # matches planning.md retrieval approach

# Load the model once at import time and reuse it for both indexing and
# querying. Using the same model on both sides is essential: query and document
# vectors must live in the same space to be comparable.
_model: SentenceTransformer | None = None


def get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(MODEL_NAME)
    return _model


def get_collection() -> chromadb.Collection:
    """Open (or create) the persistent collection.

    `hnsw:space=cosine` tells Chroma to rank by cosine distance. all-MiniLM is
    trained with cosine similarity, so this matches the model's geometry — the
    default (L2) would give worse rankings.
    """
    client = chromadb.PersistentClient(path=str(DB_DIR))
    return client.get_or_create_collection(
        name=COLLECTION_NAME, metadata={"hnsw:space": "cosine"}
    )


# --------------------------------------------------------------------------- #
# Indexing
# --------------------------------------------------------------------------- #
def load_chunks() -> list[dict]:
    if not CHUNKS_FILE.exists():
        raise FileNotFoundError(
            f"{CHUNKS_FILE} not found — run scripts/chunk_documents.py first."
        )
    with CHUNKS_FILE.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def build_index() -> chromadb.Collection:
    """Embed every chunk and (re)store it in ChromaDB."""
    chunks = load_chunks()
    print(f"Loaded {len(chunks)} chunks from {CHUNKS_FILE.name}")

    # Start clean so re-running doesn't leave stale vectors behind.
    client = chromadb.PersistentClient(path=str(DB_DIR))
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass  # didn't exist yet
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME, metadata={"hnsw:space": "cosine"}
    )

    model = get_model()
    print(f"Model max sequence length: {model.max_seq_length} tokens")

    ids = [c["id"] for c in chunks]
    texts = [c["text"] for c in chunks]
    metadatas = [c["metadata"] for c in chunks]

    # encode() turns text into a list of float vectors. normalize_embeddings
    # pairs with cosine space; batching keeps memory bounded.
    print("Embedding chunks...")
    embeddings = model.encode(
        texts,
        batch_size=64,
        show_progress_bar=True,
        normalize_embeddings=True,
    ).tolist()

    # Sanity-check the 256-token claim from planning.md against real tokenization.
    tokenizer = model.tokenizer
    token_lengths = [len(tokenizer.encode(t)) for t in texts]
    over = sum(1 for n in token_lengths if n > model.max_seq_length)
    print(
        f"Token lengths: max={max(token_lengths)} "
        f"(limit {model.max_seq_length}); {over} chunk(s) would be truncated"
    )

    collection.add(ids=ids, embeddings=embeddings, documents=texts, metadatas=metadatas)
    print(f"Stored {collection.count()} vectors in '{COLLECTION_NAME}' at {DB_DIR.name}/")
    return collection


# --------------------------------------------------------------------------- #
# Retrieval
# --------------------------------------------------------------------------- #
def retrieve(query: str, k: int = TOP_K) -> list[dict]:
    """Return the k chunks most similar to `query`.

    The query is embedded with the same model and normalization used for the
    documents, then Chroma finds nearest neighbours by cosine distance. We
    convert distance -> similarity (1 - distance) for an intuitive score.
    """
    collection = get_collection()
    query_vec = get_model().encode(
        [query], normalize_embeddings=True
    ).tolist()

    res = collection.query(
        query_embeddings=query_vec,
        n_results=k,
        include=["documents", "metadatas", "distances"],
    )

    results = []
    for doc, meta, dist in zip(
        res["documents"][0], res["metadatas"][0], res["distances"][0]
    ):
        results.append({"text": doc, "metadata": meta, "similarity": round(1 - dist, 3)})
    return results


# --------------------------------------------------------------------------- #
# Demo
# --------------------------------------------------------------------------- #
DEMO_QUERIES = [
    "Who is the highest rated professor?",
    "Which professor is better for CSCI 570?",
    "Who researches cyber-physical systems?",
]


def main() -> int:
    build_index()
    for q in DEMO_QUERIES:
        print("\n" + "=" * 70)
        print("QUERY:", q)
        for i, hit in enumerate(retrieve(q), 1):
            m = hit["metadata"]
            tag = m.get("professor") or m.get("thread_title") or m.get("source_type")
            print(f"  [{i}] sim={hit['similarity']} ({m['source_type']} · {tag})")
            print("      " + hit["text"][:160].replace("\n", " ") + "…")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
