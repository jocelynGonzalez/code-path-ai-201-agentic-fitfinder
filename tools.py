"""
tools.py

The three required FitFindr tools. Each tool is a standalone function that
can be called and tested independently before being wired into the agent loop.

Complete and test each tool before moving to agent.py.

Tools:
    search_listings(description, size, max_price)  → list[dict]
    suggest_outfit(new_item, wardrobe)              → str
    create_fit_card(outfit, new_item)               → str
"""

import os
import re

from dotenv import load_dotenv
from groq import Groq

from utils.data_loader import load_listings

load_dotenv()


# ── Groq client ───────────────────────────────────────────────────────────────

def _get_groq_client():
    """Initialize and return a Groq client using GROQ_API_KEY from .env."""
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise ValueError(
            "GROQ_API_KEY not set. Add it to a .env file in the project root."
        )
    return Groq(api_key=api_key)


# ── Tool 1: search_listings ───────────────────────────────────────────────────

def search_listings(
    description: str,
    size: str | None = None,
    max_price: float | None = None,
) -> list[dict]:
    """
    Search the mock listings dataset for items matching the description,
    optional size, and optional price ceiling.

    Args:
        description: Keywords describing what the user is looking for
                     (e.g., "vintage graphic tee").
        size:        Size string to filter by, or None to skip size filtering.
                     Matching is case-insensitive (e.g., "M" matches "S/M").
        max_price:   Maximum price (inclusive), or None to skip price filtering.

    Returns:
        A list of matching listing dicts, sorted by relevance (best match first).
        Returns an empty list if nothing matches — does NOT raise an exception.

    Each listing dict has the following fields:
        id, title, description, category, style_tags (list), size,
        condition, price (float), colors (list), brand, platform

    TODO:
        1. Load all listings with load_listings().
        2. Filter by max_price and size (if provided).
        3. Score each remaining listing by keyword overlap with `description`.
        4. Drop any listings with a score of 0 (no relevant matches).
        5. Sort by score, highest first, and return the listing dicts.

    Before writing code, fill in the Tool 1 section of planning.md.
    """
    listings = load_listings()

    # 1. Tokenize the description into lowercase keywords (drop tiny stopwords).
    stopwords = {"a", "an", "the", "for", "and", "or", "of", "to", "in", "with",
                 "looking", "want", "need", "find", "some", "any", "my"}
    keywords = [
        w for w in re.findall(r"[a-z0-9]+", description.lower())
        if w not in stopwords
    ]

    results = []
    for listing in listings:
        # 2. Filter by max_price (inclusive).
        if max_price is not None and listing["price"] > max_price:
            continue

        # 2. Filter by size (case-insensitive substring, e.g. "M" matches "S/M").
        if size is not None and size.strip():
            if size.strip().lower() not in str(listing.get("size", "")).lower():
                continue

        # 3. Score by keyword overlap against the listing's searchable text.
        searchable = " ".join([
            listing.get("title") or "",
            listing.get("description") or "",
            listing.get("category") or "",
            listing.get("brand") or "",
            " ".join(listing.get("style_tags") or []),
            " ".join(listing.get("colors") or []),
        ]).lower()

        score = sum(1 for kw in keywords if kw in searchable)

        # 4. Drop listings with no relevant keyword matches.
        if score > 0:
            results.append((score, listing))

    # 5. Sort by score (highest first) and return the top 3 listing dicts.
    results.sort(key=lambda pair: pair[0], reverse=True)
    return [listing for _, listing in results[:3]]


# ── Tool 2: suggest_outfit ────────────────────────────────────────────────────

def suggest_outfit(new_item: dict, wardrobe: dict) -> str:
    """
    Given a thrifted item and the user's wardrobe, suggest 1–2 complete outfits.

    Args:
        new_item: A listing dict (the item the user is considering buying).
        wardrobe: A wardrobe dict with an 'items' key containing a list of
                  wardrobe item dicts. May be empty — handle this gracefully.

    Returns:
        A non-empty string with outfit suggestions.
        If the wardrobe is empty, offer general styling advice for the item
        rather than raising an exception or returning an empty string.

    TODO:
        1. Check whether wardrobe['items'] is empty.
        2. If empty: call the LLM with a prompt for general styling ideas
           (what kinds of items pair well, what vibe it suits, etc.).
        3. If not empty: format the wardrobe items into a prompt and ask
           the LLM to suggest specific outfit combinations using the new item
           and named pieces from the wardrobe.
        4. Return the LLM's response as a string.

    Before writing code, fill in the Tool 2 section of planning.md.
    """
    client = _get_groq_client()
    model = "llama-3.3-70b-versatile"

    # Describe the new item once for either prompt path.
    item_desc = (
        f"- Title: {new_item.get('title') or 'Unknown item'}\n"
        f"- Category: {new_item.get('category') or 'unknown'}\n"
        f"- Colors: {', '.join(new_item.get('colors') or []) or 'unspecified'}\n"
        f"- Style tags: {', '.join(new_item.get('style_tags') or []) or 'unspecified'}\n"
        f"- Description: {new_item.get('description') or ''}"
    )

    items = wardrobe.get("items") or []

    # 1. Empty wardrobe → 2. general styling advice (don't crash, don't return "").
    if not items:
        prompt = (
            "A shopper is considering buying this secondhand item but hasn't "
            "added anything to their wardrobe yet:\n\n"
            f"{item_desc}\n\n"
            "Give general styling advice in 2-3 sentences: what kinds of pieces "
            "pair well with it, what occasions or vibe it suits, and how to wear "
            "it. Do not invent specific items the shopper owns."
        )
    else:
        # 3. Non-empty wardrobe → format the items and ask for specific combos.
        wardrobe_lines = []
        for w in items:
            colors = ", ".join(w.get("colors") or [])
            tags = ", ".join(w.get("style_tags") or [])
            notes = w.get("notes") or ""
            wardrobe_lines.append(
                f"- {w.get('name') or w.get('id') or 'item'} "
                f"({w.get('category') or 'unknown'}; colors: {colors or 'n/a'}; "
                f"style: {tags or 'n/a'}){f'; {notes}' if notes else ''}"
            )
        wardrobe_text = "\n".join(wardrobe_lines)

        prompt = (
            "A shopper is considering buying this secondhand item:\n\n"
            f"{item_desc}\n\n"
            "Here is what they already own:\n\n"
            f"{wardrobe_text}\n\n"
            "Suggest 1-2 complete outfits that pair the new item with specific, "
            "named pieces from their wardrobe above. Refer to the wardrobe items "
            "by name, explain why they work together, and add a short styling tip. "
            "Keep it to a few sentences and only use pieces that actually appear "
            "in their wardrobe."
        )

    # 4. Call the LLM and return its response as a string.
    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": "You are FitFindr, a friendly secondhand-fashion "
                           "stylist who gives concise, practical outfit advice.",
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0.7,
    )
    return response.choices[0].message.content.strip()


# ── Tool 3: create_fit_card ───────────────────────────────────────────────────

def create_fit_card(outfit: str, new_item: dict) -> str:
    """
    Generate a short, shareable outfit caption for the thrifted find.

    Args:
        outfit:   The outfit suggestion string from suggest_outfit().
        new_item: The listing dict for the thrifted item.

    Returns:
        A 2–4 sentence string usable as an Instagram/TikTok caption.
        If outfit is empty or missing, return a descriptive error message
        string — do NOT raise an exception.

    The caption should:
    - Feel casual and authentic (like a real OOTD post, not a product description)
    - Mention the item name, price, and platform naturally (once each)
    - Capture the outfit vibe in specific terms
    - Sound different each time for different inputs (use higher LLM temperature)

    TODO:
        1. Guard against an empty or whitespace-only outfit string.
        2. Build a prompt that gives the LLM the item details and the outfit,
           and asks for a caption matching the style guidelines above.
        3. Call the LLM and return the response.

    Before writing code, fill in the Tool 3 section of planning.md.
    """
    # 1. Guard against an empty or whitespace-only outfit string.
    if not outfit or not outfit.strip():
        return (
            "Can't make a fit card yet — no outfit suggestion was provided. "
            "Try running the search again to generate an outfit first."
        )

    client = _get_groq_client()
    model = "llama-3.3-70b-versatile"

    title = new_item.get("title") or "this thrifted find"
    price = new_item.get("price")
    price_str = f"${price:.2f}" if isinstance(price, (int, float)) else "a steal"
    platform = new_item.get("platform") or "secondhand"

    # 2. Build the prompt with the item details + outfit and the style rules.
    prompt = (
        "Write a short, shareable Instagram/TikTok OOTD caption for a thrifted "
        "fashion find.\n\n"
        f"Item: {title}\n"
        f"Price: {price_str}\n"
        f"Bought on: {platform}\n"
        f"Outfit it's styled in: {outfit}\n\n"
        "Guidelines:\n"
        "- 2-4 sentences, casual and authentic like a real OOTD post (NOT a "
        "product description).\n"
        f"- Mention the item name, the price ({price_str}), and the platform "
        f"({platform}) naturally, each only once.\n"
        "- Capture the outfit vibe in specific terms.\n"
        "- Feel free to use a few emojis and hashtags.\n"
        "Return only the caption text."
    )

    # 3. Call the LLM (high temperature for variety) and return the response.
    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": "You are FitFindr, writing fun, authentic OOTD "
                           "captions for secondhand fashion finds.",
            },
            {"role": "user", "content": prompt},
        ],
        temperature=1.0,
    )
    return response.choices[0].message.content.strip()
