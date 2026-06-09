"""Turn the scraped JSON documents into embedding-ready chunks.

Reads every file under documents/{rmp,reddit,usc_bio}/ and applies a different
rule per source (see planning.md -> Chunking Strategy):

  RMP      one chunk per review, prefixed with professor + class + rating so a
           bare comment ("easy A") stays attributable. Plus one summary chunk
           per professor built from the avg-rating metadata.
  Reddit   one chunk per comment, prefixed with the thread title + parent
           comment for context. Pure-acknowledgment comments are dropped.
  Bios     one chunk per structured field (title / education / research), and
           the long biography paragraph split at <=500 chars / 50 overlap so it
           stays under MiniLM's 256-token window.

Every chunk is a dict: {"id", "text", "metadata"}. `text` is what gets
embedded; `metadata` is flat (str/int/float/bool only) so it drops straight
into ChromaDB in Milestone 4. Output is written to chunks.jsonl (one JSON
object per line) at the project root.
"""

from __future__ import annotations

import glob
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "documents"
OUTPUT = ROOT / "chunks.jsonl"

# Bio paragraphs are the only text long enough to need splitting.
BIO_CHUNK_SIZE = 500
BIO_OVERLAP = 50

# Reddit comments shorter than this, or that are just acknowledgments, are noise.
MIN_COMMENT_CHARS = 15


# --------------------------------------------------------------------------- #
# Shared helpers
# --------------------------------------------------------------------------- #
def split_text(text: str, size: int, overlap: int) -> list[str]:
    """Split long text into <=size-char pieces on word boundaries.

    Greedy word packing: fill a piece up to `size`, then start the next piece
    `overlap` characters back so a sentence cut across the boundary still
    appears (in part) in both chunks. Short text returns a single piece.
    """
    text = text.strip()
    if len(text) <= size:
        return [text] if text else []

    words = text.split()
    chunks: list[str] = []
    current: list[str] = []
    length = 0
    for word in words:
        # +1 for the space we'll join with.
        if length + len(word) + 1 > size and current:
            chunks.append(" ".join(current))
            # Carry the tail of the current chunk forward as overlap.
            tail, tail_len = [], 0
            for w in reversed(current):
                if tail_len + len(w) + 1 > overlap:
                    break
                tail.insert(0, w)
                tail_len += len(w) + 1
            current, length = tail, tail_len
        current.append(word)
        length += len(word) + 1
    if current:
        chunks.append(" ".join(current))
    return chunks


def clean_meta(meta: dict) -> dict:
    """Keep only Chroma-safe scalar values (drop None / empty)."""
    out = {}
    for key, value in meta.items():
        if value is None or value == "":
            continue
        if isinstance(value, (str, int, float, bool)):
            out[key] = value
    return out


def make_chunk(chunk_id: str, text: str, metadata: dict) -> dict:
    return {"id": chunk_id, "text": text.strip(), "metadata": clean_meta(metadata)}


# --------------------------------------------------------------------------- #
# RMP
# --------------------------------------------------------------------------- #
def chunk_rmp(data: dict) -> list[dict]:
    name = data["name"]
    pid = data["professor_id"]
    chunks: list[dict] = []

    # One summary chunk per professor — answers "who is highest rated?" directly.
    summary = (
        f"{name} ({data.get('department','')}, {data.get('school','')}) "
        f"overall RateMyProfessors rating: {data.get('avg_rating')}/5 "
        f"from {data.get('num_ratings')} ratings; "
        f"average difficulty {data.get('avg_difficulty')}/5"
    )
    if data.get("would_take_again_percent") not in (None, -1):
        summary += f"; {round(data['would_take_again_percent'])}% would take again"
    chunks.append(
        make_chunk(
            f"rmp:{pid}:summary",
            summary + ".",
            {
                "source_type": "rmp",
                "professor": name,
                "url": data.get("url"),
                "avg_rating": data.get("avg_rating"),
                "num_ratings": data.get("num_ratings"),
                "is_summary": True,
            },
        )
    )

    # One chunk per review.
    for i, review in enumerate(data["reviews"]):
        comment = review.get("comment", "").strip()
        if not comment:
            continue
        cls = review.get("class") or "Unknown course"
        prefix = (
            f"Review of professor {name} for {cls} "
            f"(quality {review.get('quality')}/5, difficulty {review.get('difficulty')}/5): "
        )
        chunks.append(
            make_chunk(
                f"rmp:{pid}:r{i}",
                prefix + comment,
                {
                    "source_type": "rmp",
                    "professor": name,
                    "course": review.get("class"),
                    "quality": review.get("quality"),
                    "difficulty": review.get("difficulty"),
                    "date": review.get("date"),
                    "url": data.get("url"),
                },
            )
        )
    return chunks


# --------------------------------------------------------------------------- #
# Reddit
# --------------------------------------------------------------------------- #
_THANKS = re.compile(r"thank", re.I)


def is_low_value(body: str) -> bool:
    """Drop tiny or acknowledgment-only comments that add noise, not signal."""
    text = body.strip()
    if len(text) < MIN_COMMENT_CHARS:
        return True
    # Short "thanks/this helps" replies carry no information about a professor.
    if _THANKS.search(text) and len(text) < 60:
        return True
    return False


def truncate(text: str, limit: int = 150) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def chunk_reddit(data: dict) -> list[dict]:
    title = data["title"]
    tid = data["thread_id"]
    chunks: list[dict] = []
    last_at_depth: dict[int, dict] = {}  # depth -> most recent comment, for parent lookup

    for i, comment in enumerate(data["comments"]):
        depth = comment.get("depth", 0)
        parent = last_at_depth.get(depth - 1)
        last_at_depth[depth] = comment

        if is_low_value(comment["body"]):
            continue

        context = [f"Thread: {title}"]
        if parent:
            context.append(f'Replying to {parent["author"]}: "{truncate(parent["body"])}"')
        context.append(f'{comment["author"]}: {comment["body"]}')
        text = "\n".join(context)

        chunks.append(
            make_chunk(
                f"reddit:{tid}:c{i}",
                text,
                {
                    "source_type": "reddit",
                    "subreddit": data.get("subreddit"),
                    "thread_title": title,
                    "author": comment.get("author"),
                    "score": comment.get("score"),
                    "url": data.get("url"),
                },
            )
        )
    return chunks


# --------------------------------------------------------------------------- #
# USC bios
# --------------------------------------------------------------------------- #
def chunk_bio(data: dict) -> list[dict]:
    name = data["name"]
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    url = data.get("url")
    chunks: list[dict] = []

    def add(field: str, text: str, idx: int = 0) -> None:
        chunks.append(
            make_chunk(
                f"bio:{slug}:{field}:{idx}",
                text,
                {"source_type": "bio", "professor": name, "field": field, "url": url},
            )
        )

    if data.get("title"):
        add("title", f"{name} is {data['title']} at USC Viterbi.")

    if data.get("education"):
        add("education", f"{name} education: " + "; ".join(data["education"]) + ".")

    # The biography is the one field long enough to split.
    bio = data.get("biography", "")
    for idx, piece in enumerate(split_text(bio, BIO_CHUNK_SIZE, BIO_OVERLAP)):
        add("biography", f"Biography of {name}: {piece}", idx)

    research = data.get("research_interests")
    if isinstance(research, list):
        research = "; ".join(research)
    if research:
        for idx, piece in enumerate(split_text(research, BIO_CHUNK_SIZE, BIO_OVERLAP)):
            add("research", f"{name} research interests: {piece}", idx)

    return chunks


# --------------------------------------------------------------------------- #
# Driver
# --------------------------------------------------------------------------- #
HANDLERS = {"rmp": chunk_rmp, "reddit": chunk_reddit, "usc_bio": chunk_bio}


def main() -> int:
    all_chunks: list[dict] = []
    counts: dict[str, int] = {}

    for source_dir, handler in HANDLERS.items():
        for path in sorted(glob.glob(str(DOCS / source_dir / "*.json"))):
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            produced = handler(data)
            all_chunks.extend(produced)
            counts[source_dir] = counts.get(source_dir, 0) + len(produced)

    with OUTPUT.open("w", encoding="utf-8") as fh:
        for chunk in all_chunks:
            fh.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    lengths = [len(c["text"]) for c in all_chunks]
    print(f"Wrote {len(all_chunks)} chunks to {OUTPUT.relative_to(ROOT)}")
    for src, n in counts.items():
        print(f"  {src:<8} {n} chunks")
    if lengths:
        print(
            f"  text length: min={min(lengths)} "
            f"median={sorted(lengths)[len(lengths)//2]} max={max(lengths)} chars"
        )
        over = sum(1 for x in lengths if x > 1000)
        print(f"  chunks over ~1000 chars (256-token risk): {over}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
