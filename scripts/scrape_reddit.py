"""Scrape Reddit threads via Reddit's built-in JSON endpoint.

Any Reddit thread URL becomes structured JSON by appending ".json":
    https://www.reddit.com/r/USC/comments/<id>/...        (HTML page)
    https://www.reddit.com/r/USC/comments/<id>/....json   (same data as JSON)

The JSON response is a 2-element list:
    [0] -> the post (the "Link")
    [1] -> the comment tree (nested "replies")
We walk the tree recursively and emit one record per comment, which lines up
with the "one comment per chunk" chunking strategy in planning.md.

IMPORTANT — User-Agent / 403s:
    Reddit blocks generic/empty User-Agents AND blocks many datacenter/cloud
    IP ranges outright. If you get HTTP 403 here, it is almost always your IP
    (e.g. running from a CI box or sandbox), not the code. Run it from your own
    machine. If you still get blocked, use Reddit's OAuth API with a registered
    app (see the note at the bottom of this file).
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import requests

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "documents" / "reddit"

# Thread URLs from planning.md.
THREADS = [
    "https://www.reddit.com/r/USC/comments/1grei9a/mate_szabo_vs_shahriar_shamsian_for_csci_570/",
    "https://www.reddit.com/r/NEU/comments/1opfx6s/hows_computer_systems_cs5600_with_prof_xiang_ren/",
]

# Reddit asks for a descriptive, unique UA in the form:
# <platform>:<app id>:<version> (by /u/<username>)
USER_AGENT = "windows:unofficial-guide-scraper:1.0 (by /u/your_reddit_username)"


def to_json_url(thread_url: str) -> str:
    base = thread_url.split("?")[0].rstrip("/")
    return f"{base}.json?raw_json=1"


def walk_comments(children: list, out: list, depth: int = 0) -> None:
    """Recursively collect comment bodies from the Reddit comment tree."""
    for child in children:
        if child.get("kind") != "t1":  # t1 = comment; skip "more" stubs etc.
            continue
        data = child["data"]
        body = (data.get("body") or "").strip()
        if body and body not in ("[deleted]", "[removed]"):
            out.append(
                {
                    "author": data.get("author"),
                    "body": clean(body),
                    "score": data.get("score"),
                    "depth": depth,
                    "created_utc": data.get("created_utc"),
                }
            )
        replies = data.get("replies")
        if isinstance(replies, dict):
            walk_comments(replies["data"]["children"], out, depth + 1)


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def fetch_thread(session: requests.Session, thread_url: str) -> dict:
    resp = session.get(to_json_url(thread_url), timeout=30)
    if resp.status_code == 403:
        raise RuntimeError(
            "403 Forbidden — Reddit is blocking this request (most likely your "
            "IP, not the code). Run from your own machine or use OAuth."
        )
    resp.raise_for_status()
    payload = resp.json()

    post = payload[0]["data"]["children"][0]["data"]
    comments: list = []
    walk_comments(payload[1]["data"]["children"], comments)

    return {
        "thread_id": post.get("id"),
        "subreddit": post.get("subreddit"),
        "title": post.get("title"),
        "selftext": clean(post.get("selftext") or ""),
        "score": post.get("score"),
        "url": thread_url,
        "num_comments_collected": len(comments),
        "comments": comments,
    }


def main() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})

    failures = 0
    for url in THREADS:
        try:
            data = fetch_thread(session, url)
        except Exception as exc:  # noqa: BLE001
            print(f"  FAILED {url}: {exc}", file=sys.stderr)
            failures += 1
            continue

        slug = re.sub(r"[^a-z0-9]+", "_", (data["title"] or data["thread_id"]).lower())[:50].strip("_")
        out_path = OUTPUT_DIR / f"{data['subreddit']}_{slug}.json"
        out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        print(
            f"  r/{data['subreddit']}: {data['num_comments_collected']:>3} comments "
            f"-> {out_path.relative_to(OUTPUT_DIR.parent.parent)}"
        )
        time.sleep(2)  # Reddit rate-limits; stay well under

    if failures:
        print(f"\nDone with {failures} failure(s).", file=sys.stderr)
        return 1
    print("\nDone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


# ---------------------------------------------------------------------------
# If the .json endpoint stays blocked, switch to Reddit's OAuth API:
#   1. Create an app at https://www.reddit.com/prefs/apps  (type: "script")
#   2. pip install praw
#   3.
#        import praw
#        reddit = praw.Reddit(client_id="...", client_secret="...",
#                             user_agent="windows:unofficial-guide:1.0 (by /u/you)")
#        sub = reddit.submission(url="<thread url>")
#        sub.comments.replace_more(limit=None)
#        for c in sub.comments.list():
#            print(c.body)
# ---------------------------------------------------------------------------
