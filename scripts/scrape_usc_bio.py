"""Scrape USC Viterbi faculty biography pages.

Unlike RateMyProfessors, these pages are plain server-rendered HTML — the bio
text is already in the response, so a single requests.get() + light parsing is
enough (no GraphQL, no headless browser).

The pages have a consistent structure we key off of:
    <h1 class="facultyname">NAME</h1>
    ...title line...
    <div class="education-piece"><h2>Education</h2><ul><li>...</li></ul></div>
    <div class="biography-piece"><h2>Biography</h2><hr/>...paragraph...</div>
    <div class="research-piece">...</div>
    <div class="awards-piece">...</div>

We extract each section separately so the chunker can treat them differently
(per planning.md: long Biography paragraphs vs. short sectioned lists).

Parsing uses only the standard library (html.parser / html.unescape) so there
is no extra dependency to install.
"""

from __future__ import annotations

import html
import json
import re
import sys
import time
from html.parser import HTMLParser
from pathlib import Path

import requests

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "documents" / "usc_bio"

# Bio URLs from planning.md.
BIOS = [
    "https://viterbi.usc.edu/directory/faculty/Shamsian/Shahriar",
    "https://viterbi.usc.edu/directory/faculty/Sharan/Vatsal",
    "https://viterbi.usc.edu/directory/faculty/Deshmukh/Jyotirmoy",
]

# Section divs we know the page uses, in display order.
PIECES = ["education", "biography", "research", "awards"]

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


def clean(text: str) -> str:
    """Unescape entities and collapse whitespace."""
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def strip_tags(fragment: str) -> str:
    """Clean text from a small inline fragment (name/title spans)."""
    return clean(re.sub(r"<[^>]+>", " ", fragment))


class PieceExtractor(HTMLParser):
    """Pull the inner text of each `<div class="X-piece">` section.

    Tracks div nesting so an empty `<div class="research-piece"></div>` yields
    nothing instead of bleeding into the next sibling (e.g. the page footer).
    The section's own <h2> heading is skipped.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.div_depth = 0
        self.active: str | None = None
        self.active_depth: int | None = None
        self.in_h2 = False
        self.in_li = False
        self.sections: dict[str, dict[str, list[str]]] = {}
        self._li_buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "div":
            self.div_depth += 1
            if self.active is None:
                classes = dict(attrs).get("class", "").split()
                for piece in PIECES:
                    if f"{piece}-piece" in classes:
                        self.active = piece
                        self.active_depth = self.div_depth
                        self.sections[piece] = {"text": [], "items": []}
                        break
        elif tag == "h2":
            self.in_h2 = True
        elif tag == "li" and self.active:
            self.in_li = True
            self._li_buf = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "div":
            if self.active and self.div_depth == self.active_depth:
                self.active = None
                self.active_depth = None
            self.div_depth -= 1
        elif tag == "h2":
            self.in_h2 = False
        elif tag == "li" and self.active:
            self.in_li = False
            item = clean("".join(self._li_buf))
            if item:
                self.sections[self.active]["items"].append(item)

    def handle_data(self, data: str) -> None:
        if not self.active or self.in_h2:
            return
        if self.in_li:
            self._li_buf.append(data)
        else:
            self.sections[self.active]["text"].append(data)


def parse_bio(html_text: str, url: str) -> dict:
    name_m = re.search(r'<h1 class="facultyname">(.*?)</h1>', html_text, re.S | re.I)
    name = strip_tags(name_m.group(1)) if name_m else ""

    # Title/position lives in its own span right after the name.
    title_m = re.search(
        r'<span class="faculty_academic_title">(.*?)</span>', html_text, re.S | re.I
    )
    title = strip_tags(title_m.group(1)) if title_m else ""

    extractor = PieceExtractor()
    extractor.feed(html_text)
    sections = extractor.sections

    def text_of(piece: str) -> str:
        return clean("".join(sections.get(piece, {}).get("text", [])))

    def items_of(piece: str) -> list[str]:
        return sections.get(piece, {}).get("items", [])

    return {
        "name": name,
        "title": title,
        "url": url,
        "education": items_of("education"),
        "biography": text_of("biography"),
        # Research can be a paragraph or a list, depending on the professor.
        "research_interests": text_of("research") or items_of("research"),
        "awards": items_of("awards"),
    }


def main() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    failures = 0
    for url in BIOS:
        try:
            resp = session.get(url, timeout=30)
            resp.raise_for_status()
            data = parse_bio(resp.text, url)
            if not data["name"]:
                raise RuntimeError("could not find facultyname — page layout changed?")
        except Exception as exc:  # noqa: BLE001
            print(f"  FAILED {url}: {exc}", file=sys.stderr)
            failures += 1
            continue

        slug = re.sub(r"[^a-z0-9]+", "_", data["name"].lower()).strip("_")
        out_path = OUTPUT_DIR / f"{slug}.json"
        out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        bio_len = len(data["biography"])
        print(
            f"  {data['name']:<22} title='{data['title'][:40]}' "
            f"bio={bio_len} chars -> {out_path.relative_to(OUTPUT_DIR.parent.parent)}"
        )
        time.sleep(1)

    if failures:
        print(f"\nDone with {failures} failure(s).", file=sys.stderr)
        return 1
    print("\nDone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
