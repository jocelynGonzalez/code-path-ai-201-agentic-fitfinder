# FitFindr — Starter Kit

This starter kit contains everything you need to begin Project 2.

## What's Included

```
ai201-project2-fitfindr-starter/
├── data/
│   ├── listings.json          # 40 mock secondhand listings
│   └── wardrobe_schema.json   # Wardrobe format + example wardrobe
├── utils/
│   └── data_loader.py         # Helper functions for loading the data
├── planning.md                # Your planning template — fill this out first
└── requirements.txt           # Python dependencies
```

## Setup

```bash
pip install -r requirements.txt
```

Set your Groq API key in a `.env` file (get a free key at [console.groq.com](https://console.groq.com)):
```
GROQ_API_KEY=your_key_here
```

## The Mock Listings Dataset

`data/listings.json` contains 40 mock secondhand listings across categories (tops, bottoms, outerwear, shoes, accessories) and styles (vintage, y2k, grunge, cottagecore, streetwear, and more).

Each listing has: `id`, `title`, `description`, `category`, `style_tags`, `size`, `condition`, `price`, `colors`, `brand`, and `platform`.

Load it with:
```python
from utils.data_loader import load_listings
listings = load_listings()
```

## The Wardrobe Schema

`data/wardrobe_schema.json` defines the format your agent uses to represent a user's existing wardrobe. It includes:

- `schema`: field definitions for a wardrobe item
- `example_wardrobe`: a sample wardrobe with 10 items you can use for testing
- `empty_wardrobe`: a starting template for a new user

Load an example wardrobe with:
```python
from utils.data_loader import get_example_wardrobe
wardrobe = get_example_wardrobe()
```

## Where to Start

1. **Read `planning.md` and fill it out before writing any code.**
2. Verify the data loads correctly by running `python utils/data_loader.py`.
3. Build and test each tool individually before connecting them through your planning loop.

Your implementation files go in this same directory. There's no required file structure for your agent code — organize it however makes sense for your design.

---

## Running

```bash
python agent.py        # CLI: runs the happy path + a no-results path
python app.py          # Gradio UI at http://localhost:7860
python -m pytest tests/test_tools.py -v   # test suite (no API key needed — LLM is mocked)
```

---

## Tool Inventory

The agent uses three tools, each a standalone function in [`tools.py`](tools.py).

### 1. `search_listings`

- **Purpose:** Search the mock listings dataset for items matching the user's
  description, size, and price ceiling, ranked by relevance.
- **Inputs:**
  - `description` (`str`) — keywords describing the item, e.g. `"vintage graphic tee"`.
  - `size` (`str | None`) — size to filter by; case-insensitive substring match
    (`"M"` matches `"S/M"`). `None` skips size filtering.
  - `max_price` (`float | None`) — inclusive price ceiling. `None` skips price filtering.
- **Output:** `list[dict]` — up to **3** matching listing dicts, sorted by
  relevance (best first). Each dict has `id`, `title`, `description`, `category`,
  `style_tags`, `size`, `condition`, `price`, `colors`, `brand`, `platform`.
  Returns `[]` when nothing matches (never raises).

### 2. `suggest_outfit`

- **Purpose:** Pair the chosen item with the user's wardrobe and describe one or
  two cohesive outfits, with styling tips. Calls the Groq LLM.
- **Inputs:**
  - `new_item` (`dict`) — a listing dict (the top result from `search_listings`).
  - `wardrobe` (`dict`) — `{"items": [...]}`; each item has `id`, `name`,
    `category`, `colors`, `style_tags`, `notes`. May be empty.
- **Output:** `str` — a few sentences of outfit/styling advice. Always non-empty.

### 3. `create_fit_card`

- **Purpose:** Turn the outfit into a casual, shareable Instagram/TikTok caption.
  Calls the Groq LLM at high temperature for variety.
- **Inputs:**
  - `outfit` (`str`) — the suggestion string from `suggest_outfit`.
  - `new_item` (`dict`) — the listing dict for the find.
- **Output:** `str` — a 2–4 sentence caption mentioning the item name, price, and
  platform once each. Returns a descriptive error string if `outfit` is empty.

Both LLM tools use Groq's `llama-3.3-70b-versatile`.

---

## Planning Loop

The loop lives in `run_agent(query, wardrobe)` in [`agent.py`](agent.py). It is
**linear with one branch point** — it decides the next tool by inspecting the
result of the previous one:

1. **Initialize** a fresh `session` dict.
2. **Parse** the query into `{description, size, max_price}` with `_parse_query()`
   (regex: `under $30` / `$30` → price; `size M` / standalone `M` → size; the
   rest → description).
3. **`search_listings`** with the parsed params.
   - **Branch:** if the result list is empty, set `session["error"]` to a helpful
     message and **return early** — `suggest_outfit` and `create_fit_card` are
     never called with empty input.
4. **Select** the top result (`search_results[0]`) as `selected_item`.
5. **`suggest_outfit`** with the selected item and wardrobe.
6. **`create_fit_card`** with the suggestion and selected item.
7. **Return** the completed session.

The loop knows it's done when it reaches step 7 (success) or returns early at the
step-3 branch (no results).

---

## State Management

All state for one interaction lives in a single `session` dict created by
`_new_session()`. It is the **single source of truth**: every step reads its
inputs from the session and writes its output back, so no tool result is passed
around as a loose variable.

| Field | Set by | Consumed by |
|-------|--------|-------------|
| `query` | init | `_parse_query` |
| `parsed` | step 2 | `search_listings` |
| `search_results` | step 3 | branch check, item selection |
| `selected_item` | step 4 | `suggest_outfit`, `create_fit_card` |
| `wardrobe` | init | `suggest_outfit` |
| `outfit_suggestion` | step 5 | `create_fit_card` |
| `fit_card` | step 6 | returned to caller |
| `error` | any early exit | caller checks this first |

Data flows: `parsed → search_results → selected_item (+ wardrobe) →
outfit_suggestion (+ selected_item) → fit_card`. Callers (`agent.py`'s CLI and
`app.py`) inspect `session["error"]` first; if it's `None`, they read the output
fields.

---

## Error Handling

| Tool | Failure mode | Agent response |
|------|--------------|----------------|
| `search_listings` | No listing matches the query | Returns `[]`. The loop sets `session["error"]` (echoing the parsed size/price) and returns early — downstream tools are skipped. |
| `suggest_outfit` | Wardrobe is empty | Not a fatal error. The tool detects `wardrobe["items"]` is empty and prompts the LLM for *general* styling advice instead of naming owned pieces. Loop continues normally. |
| `create_fit_card` | `outfit` is empty/whitespace | Guard returns a descriptive error string **without calling the LLM**; the agent never crashes. |

### Concrete examples from testing

- **No-results path** (`test_search_no_results_returns_empty_list`):
  `search_listings("designer ballgown", size="XXS", max_price=5)` returns `[]`,
  and `run_agent` surfaces a message like *"No listings found for 'designer
  ballgown' (size XXS, under $5). Try a different description, a larger size, or
  a higher max price."*
- **Empty-outfit guard** (`test_create_fit_card_empty_outfit`):
  `create_fit_card("   ", item)` returns the error string and the test confirms
  the LLM was **not** called (`len(fake_groq.calls) == 0`).
- **Caption variety:** running `create_fit_card` three times on the same input
  produced three distinct captions (temperature `1.0`), confirming the
  "sound different each time" requirement.
- **Real bug caught during testing:** a listing with `"brand": null` crashed
  `search_listings` with `TypeError: sequence item 3: expected str instance,
  NoneType found`, because `.get("brand", "")` only defaults on a *missing* key,
  not a `null` value. Fixed by switching every field access to `listing.get(key)
  or ""`, which handles both missing keys and explicit `null`.

---

## Spec Reflection

What changed between the [`planning.md`](planning.md) spec and the implementation:

- **The diagram had a contradiction.** My architecture diagram showed an error
  branch when `suggest_outfit` "returned empty," but the Tool 2 spec said an empty
  wardrobe should fall back to general advice and *continue*. I resolved it in
  favor of the Tool 2 spec — `suggest_outfit` always returns a non-empty string,
  so the loop has no empty-outfit branch and I updated the diagram and error
  table to match. Lesson: the spec sections and the diagram have to be reconciled,
  not just both filled in.
- **Query parsing wasn't in the original spec.** The planning loop assumed
  parsed `description`/`size`/`max_price` already existed. Implementing it
  required adding `_parse_query()` with regex, which I documented after the fact.
- **"Smallest size" was imprecise.** The spec described `size` as "the smallest
  size," but matching is actually a case-insensitive substring check against the
  listing's size field. I kept the code behavior (it matches the data, e.g.
  `"M"` in `"S/M"`) and noted the looser wording.
- **What held up well:** the session-dict-as-single-source-of-truth design and
  the linear loop with one branch point made the implementation straightforward
  and the tools trivial to test in isolation (the LLM tools are mocked, so the
  whole suite runs offline).

## AI Usage

Instance 1: I gave Claude the Tool 1 spec and the planning loop diagram to implement Tool 1 code. It returned some code, but testing the output showed that the result was incorrect. I went back to claude and told it the expected result/item in listings.json and Claude attempted to hard code a match between the tested description and the item id. After reviewing it, I explained to Claude the error and how it should be fixed. After some dialogue, we resolved the issue. 

Instance 2: I gave claude my planning loop spec and diagram. It found a discrepancy in my diagram and allowed me to change the result so that the tools safely handle empty results. 