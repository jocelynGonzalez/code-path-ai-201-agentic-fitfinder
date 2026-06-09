"""Scrape RateMyProfessors reviews by intercepting its GraphQL API.

RMP is a React app: the reviews are not in the page HTML — the browser fetches
them from https://www.ratemyprofessors.com/graphql. We replicate that POST
request directly, so no headless browser is needed.

Two RMP-specific quirks this handles:
  1. Auth: the site ships a hardcoded public Basic token ("test:test"). Every
     request must send it or the API returns 401.
  2. IDs: GraphQL identifies a professor by a base64 node id of the form
     "Teacher-<numericId>", not the numeric id in the URL.

Output: one JSON file per professor in documents/rmp/, plus the parsed reviews
printed as a summary. Each review is a discrete object (comment, class, rating,
date...) which maps directly onto the "1 review per chunk" chunking strategy.
"""

from __future__ import annotations

import base64
import json
import re
import sys
import time
from pathlib import Path

import requests

# Public token the RMP front-end itself uses (base64 of "test:test").
AUTH_HEADER = "Basic dGVzdDp0ZXN0"
GRAPHQL_URL = "https://www.ratemyprofessors.com/graphql"

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "documents" / "rmp"

# Numeric ids taken from the RMP URLs listed in planning.md.
PROFESSORS = {
    "1279784": "Shahriar Shamsian",
    "2815923": "Vatsal Sharan",
    "913088": "Bill Cheng",
    "1184968": "Clifford Neuman",
    "2582748": "Jyotirmoy Deshmukh",
}

# How many reviews to pull per professor in one shot. RMP caps page size, so we
# also follow the cursor if there are more than `first`.
PAGE_SIZE = 100

RATINGS_QUERY = """
query TeacherRatings($id: ID!, $count: Int!, $cursor: String) {
  node(id: $id) {
    ... on Teacher {
      firstName
      lastName
      avgRating
      avgDifficulty
      numRatings
      wouldTakeAgainPercent
      department
      school { name }
      ratings(first: $count, after: $cursor) {
        pageInfo { hasNextPage endCursor }
        edges {
          node {
            comment
            class
            date
            difficultyRatingRounded
            clarityRatingRounded
            helpfulRatingRounded
            wouldTakeAgain
            grade
            attendanceMandatory
            isForOnlineClass
            isForCredit
            ratingTags
            thumbsUpTotal
            thumbsDownTotal
          }
        }
      }
    }
  }
}
"""


def node_id(numeric_id: str) -> str:
    """Encode an RMP numeric id into the base64 GraphQL node id."""
    return base64.b64encode(f"Teacher-{numeric_id}".encode()).decode()


def post_graphql(session: requests.Session, variables: dict) -> dict:
    resp = session.post(
        GRAPHQL_URL,
        json={"query": RATINGS_QUERY, "variables": variables},
        timeout=30,
    )
    resp.raise_for_status()
    payload = resp.json()
    if "errors" in payload:
        raise RuntimeError(f"GraphQL errors: {payload['errors']}")
    return payload["data"]["node"]


def fetch_professor(session: requests.Session, numeric_id: str) -> dict:
    """Fetch a professor's metadata + all reviews, following pagination."""
    gid = node_id(numeric_id)
    teacher = post_graphql(session, {"id": gid, "count": PAGE_SIZE, "cursor": None})
    if teacher is None:
        raise RuntimeError(f"No teacher found for id {numeric_id} (node id {gid})")

    edges = list(teacher["ratings"]["edges"])
    page = teacher["ratings"]["pageInfo"]
    while page["hasNextPage"]:
        time.sleep(0.5)  # be polite
        more = post_graphql(
            session, {"id": gid, "count": PAGE_SIZE, "cursor": page["endCursor"]}
        )
        edges.extend(more["ratings"]["edges"])
        page = more["ratings"]["pageInfo"]

    reviews = [normalize_review(e["node"]) for e in edges]
    return {
        "professor_id": numeric_id,
        "name": f"{teacher['firstName']} {teacher['lastName']}".strip(),
        "department": teacher.get("department"),
        "school": (teacher.get("school") or {}).get("name"),
        "avg_rating": teacher.get("avgRating"),
        "avg_difficulty": teacher.get("avgDifficulty"),
        "num_ratings": teacher.get("numRatings"),
        "would_take_again_percent": teacher.get("wouldTakeAgainPercent"),
        "url": f"https://www.ratemyprofessors.com/professor/{numeric_id}",
        "reviews": reviews,
    }


def normalize_review(node: dict) -> dict:
    """Flatten one rating node into the fields useful for chunking/embedding."""
    return {
        "comment": clean(node.get("comment")),
        "class": node.get("class"),
        "date": node.get("date"),
        "quality": node.get("clarityRatingRounded"),
        "difficulty": node.get("difficultyRatingRounded"),
        "helpful": node.get("helpfulRatingRounded"),
        "would_take_again": node.get("wouldTakeAgain"),
        "grade": node.get("grade"),
        "tags": node.get("ratingTags"),
        "thumbs_up": node.get("thumbsUpTotal"),
        "thumbs_down": node.get("thumbsDownTotal"),
        "online": node.get("isForOnlineClass"),
    }


def clean(text: str | None) -> str:
    """RMP escapes some characters; collapse whitespace for clean chunks."""
    if not text:
        return ""
    text = text.replace("&#x27;", "'").replace("&quot;", '"').replace("&amp;", "&")
    return re.sub(r"\s+", " ", text).strip()


def main() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update(
        {
            "Authorization": AUTH_HEADER,
            "Content-Type": "application/json",
            # A browser-like UA avoids the occasional bot block.
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0 Safari/537.36"
            ),
        }
    )

    failures = 0
    for numeric_id, expected_name in PROFESSORS.items():
        try:
            data = fetch_professor(session, numeric_id)
        except Exception as exc:  # noqa: BLE001 - report and continue
            print(f"  FAILED {expected_name} ({numeric_id}): {exc}", file=sys.stderr)
            failures += 1
            continue

        slug = re.sub(r"[^a-z0-9]+", "_", data["name"].lower()).strip("_")
        out_path = OUTPUT_DIR / f"{slug}_{numeric_id}.json"
        out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        print(
            f"  {data['name']:<24} {len(data['reviews']):>3} reviews "
            f"(avg {data['avg_rating']}) -> {out_path.relative_to(OUTPUT_DIR.parent.parent)}"
        )
        time.sleep(1)  # space out professors

    if failures:
        print(f"\nDone with {failures} failure(s).", file=sys.stderr)
        return 1
    print("\nDone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
