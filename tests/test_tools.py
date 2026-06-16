# tests/test_tools.py
"""
Tests for the three FitFindr tools.

search_listings is pure (no network), so it's tested directly against the
mock dataset. suggest_outfit and create_fit_card call the Groq LLM, so the
Groq client is monkeypatched with a fake that records the prompt and returns
a canned response — the tests verify our prompt-building and control flow
without making real API calls.
"""
import pytest

import tools
from tools import search_listings, suggest_outfit, create_fit_card
from utils.data_loader import get_example_wardrobe, get_empty_wardrobe


# ── fake Groq client ────────────────────────────────────────────────────────

class _FakeMessage:
    def __init__(self, content):
        self.content = content


class _FakeChoice:
    def __init__(self, content):
        self.message = _FakeMessage(content)


class _FakeResponse:
    def __init__(self, content):
        self.choices = [_FakeChoice(content)]


class _FakeCompletions:
    def __init__(self, client):
        self._client = client

    def create(self, *, model, messages, temperature, **kwargs):
        # Record what we were called with so tests can assert on it.
        self._client.calls.append(
            {"model": model, "messages": messages, "temperature": temperature}
        )
        return _FakeResponse(self._client.reply)


class _FakeChat:
    def __init__(self, client):
        self.completions = _FakeCompletions(client)


class _FakeGroqClient:
    def __init__(self, reply="A cohesive, stylish outfit suggestion."):
        self.reply = reply
        self.calls = []
        self.chat = _FakeChat(self)


@pytest.fixture
def fake_groq(monkeypatch):
    """Patch tools._get_groq_client to return a recording fake client."""
    client = _FakeGroqClient()
    monkeypatch.setattr(tools, "_get_groq_client", lambda: client)
    return client


# ── Tool 1: search_listings ───────────────────────────────────────────────────

def test_search_returns_results():
    results = search_listings("vintage graphic tee", size=None, max_price=50)
    assert isinstance(results, list)
    assert len(results) > 0
    assert all(isinstance(item, dict) for item in results)


def test_search_returns_at_most_three():
    # Spec: return 3 matching listings sorted by relevance.
    results = search_listings("vintage", size=None, max_price=None)
    assert len(results) <= 3


def test_search_price_filter():
    results = search_listings("jacket", size=None, max_price=10)
    assert all(item["price"] <= 10 for item in results)


def test_search_size_filter_case_insensitive():
    results = search_listings("jacket", size="m", max_price=None)
    # Every result's size string should contain the requested size (e.g. "S/M").
    assert all("m" in str(item.get("size", "")).lower() for item in results)


def test_search_sorted_by_relevance():
    # More specific query keywords should not raise and should stay sorted:
    # we can't assert exact order without coupling to data, but the top result
    # must contain at least one query keyword somewhere in its text.
    results = search_listings("vintage graphic tee", size=None, max_price=None)
    if results:
        top = results[0]
        haystack = " ".join([
            top.get("title") or "",
            top.get("description") or "",
            " ".join(top.get("style_tags") or []),
        ]).lower()
        assert any(kw in haystack for kw in ["vintage", "graphic", "tee"])


# Failure mode: no listings match the query → return [] (no exception).
def test_search_no_results_returns_empty_list():
    results = search_listings("designer ballgown", size="XXS", max_price=5)
    assert results == []


# ── Tool 2: suggest_outfit ──────────────────────────────────────────────────

def test_suggest_outfit_with_wardrobe(fake_groq):
    new_item = {"title": "90s Track Jacket", "category": "outerwear",
                "colors": ["navy"], "style_tags": ["vintage"]}
    result = suggest_outfit(new_item, get_example_wardrobe())
    assert isinstance(result, str)
    assert result.strip() != ""
    assert len(fake_groq.calls) == 1
    # Wardrobe items should be included in the prompt sent to the LLM.
    prompt = fake_groq.calls[0]["messages"][-1]["content"]
    assert "90s Track Jacket" in prompt
    assert "wardrobe" in prompt.lower() or "own" in prompt.lower()


# Failure mode: empty wardrobe → still returns non-empty advice, no crash.
def test_suggest_outfit_empty_wardrobe(fake_groq):
    new_item = {"title": "90s Track Jacket", "category": "outerwear"}
    result = suggest_outfit(new_item, get_empty_wardrobe())
    assert isinstance(result, str)
    assert result.strip() != ""
    assert len(fake_groq.calls) == 1
    # The general-advice prompt should not claim the shopper owns specific items.
    prompt = fake_groq.calls[0]["messages"][-1]["content"]
    assert "hasn't added anything" in prompt or "general styling" in prompt.lower()


# ── Tool 3: create_fit_card ───────────────────────────────────────────────────

def test_create_fit_card_returns_caption(fake_groq):
    fake_groq.reply = "Thrifted this 90s Track Jacket on depop for $42 ✨"
    new_item = {"title": "90s Track Jacket", "price": 42.0, "platform": "depop"}
    result = create_fit_card("Pair with jeans and sneakers.", new_item)
    assert isinstance(result, str)
    assert result.strip() != ""
    assert len(fake_groq.calls) == 1
    # Higher temperature for caption variety.
    assert fake_groq.calls[0]["temperature"] >= 0.9


# Failure mode: empty / whitespace outfit → error string, no LLM call, no crash.
def test_create_fit_card_empty_outfit(fake_groq):
    result = create_fit_card("   ", {"title": "90s Track Jacket"})
    assert isinstance(result, str)
    assert result.strip() != ""
    # Guard should short-circuit before calling the LLM.
    assert len(fake_groq.calls) == 0
