# FitFindr — planning.md

> Complete this document before writing any implementation code.
> Your spec and agent diagram are what you'll use to direct AI tools (Claude, Copilot, etc.) to generate your implementation — the more specific they are, the more useful the generated code will be.
> Your planning.md will be reviewed as part of your submission.
> Update it before starting any stretch features.

---

## Tools

List every tool your agent will use. For each tool, fill in all four fields.
You must have at least 3 tools. The three required tools are listed — add any additional tools below them.

### Tool 1: search_listings

**What it does:**
<!-- Describe what this tool does in 1–2 sentences -->
Takes a description of a clothing item, a size and max_price, searches through the listings.json data to return 3 matching listings sorted by relevance to the inputs. 

**Input parameters:**
<!-- List each parameter, its type, and what it represents -->
- `description` (str): A short description of a clothing item.
- `size` (str): Size of the clothing item.
- `max_price` (float): The maximum price of a desired clothing item.

**What it returns:**
<!-- Describe the return value — what fields does a result contain? -->
Three matching listings that match the description, size, and max price. 

**What happens if it fails or returns nothing:**
<!-- What should the agent do if no listings match? -->
If there are no matching listings, notify the user that there are no available listings with their search criteria. Suggest to the user another clothing description that does exist based on the previous size and max price. 
---

### Tool 2: suggest_outfit

**What it does:**
<!-- Describe what this tool does in 1–2 sentences -->
Selects a few items in the user's wardrobe that will pair well with the new item for a cohesive outfit. Gives styling suggestions for the new item.

**Input parameters:**
<!-- List each parameter, its type, and what it represents -->
- `new_item` (dict): A new item that is the returned result from search_listings().
- `wardrobe` (dict): The user's wardrobe. The schema is from wardrobe_schema: a dict with a list of items. Each item has an id (str), name (str), category (str), colors (list[str]), style_tags (list[str]), and notes (str).

**What it returns:**
<!-- Describe the return value -->
Returns a few sentences describing a cohesive outfit built from the new_item and items from the user's wardrobe that pairs well with the new_item. Suggests how it can be styled.

**What happens if it fails or returns nothing:**
<!-- What should the agent do if the wardrobe is empty or no outfit can be suggested? -->
If the user's wardrobe is empty or no outfit can be suggest, notify the user and have the outfit result only include the new item. Continue to Step 3.  
---

### Tool 3: create_fit_card

**What it does:**
<!-- Describe what this tool does in 1–2 sentences -->
Returns an Instagram caption emphasizing the new item and mentioning the overall outfit. 

**Input parameters:**
<!-- List each parameter, its type, and what it represents -->
- `outfit` (...): The full outfit from the output of Step 2. 
- `new_item` (...): The new item from the output of Step 1. 

**What it returns:**
<!-- Describe the return value -->
Returns an Instagram caption emphasizing the new item and mentioning the overall outfit.  

**What happens if it fails or returns nothing:**
<!-- What should the agent do if the outfit data is incomplete? -->
Allow the user to run it again and generate a new caption. 
---

### Additional Tools (if any)

<!-- Copy the block above for any tools beyond the required three -->

---

## Planning Loop

**How does your agent decide which tool to call next?**
<!-- Describe the logic your planning loop uses. What does it look at? What conditions change its behavior? How does it know when it's done? -->

After search_listing runs, check if results is empty. If results is empty, notify the user that no item with their search criteria was found and provide a suggestion based on their size and max_price listing and what is found in listings.json. If a result was returned, set selected_item=results[0] and proceed to run suggest_outfit wiath the selected_item as the new_item input. 

If suggest_outfit result is empty, notify the user that no matching outfit was found in their wardrobe or that their wardrobe is empty. Call create_fit_card with the outfit to only include the new_item. If a result was returned, pass the result to create_fit_card as the outfit input and the new_item is from selected_items. 
---

## State Management

**How does information from one tool get passed to the next?**
<!-- Describe how your agent stores and accesses state within a session. What data is tracked? How is it passed between tool calls? -->

All state for one user interaction lives in a single `session` dict created by
`_new_session(query, wardrobe)`. It is the single source of truth — every step
reads its inputs from the session and writes its output back into it, so no tool
result is ever passed around as a loose variable.

Fields tracked:
- `query` — the original user request.
- `parsed` — `{description, size, max_price}` extracted from the query by
  `_parse_query()` (regex). Feeds `search_listings`.
- `search_results` — the list returned by `search_listings`. The loop branches
  on whether this is empty.
- `selected_item` — `search_results[0]` (top match). Feeds both
  `suggest_outfit` and `create_fit_card`.
- `wardrobe` — the user's wardrobe, stored at init. Feeds `suggest_outfit`.
- `outfit_suggestion` — the string from `suggest_outfit`. Feeds `create_fit_card`.
- `fit_card` — the final caption from `create_fit_card`.
- `error` — `None` on success; set to a helpful message when a step ends the
  run early (currently only the no-results branch), in which case the later
  output fields stay `None`.

How it flows between tools: parsed params → `search_listings` →
`search_results` → `selected_item` (+ `wardrobe`) → `suggest_outfit` →
`outfit_suggestion` (+ `selected_item`) → `create_fit_card` → `fit_card`. The
caller inspects `session["error"]` first, then reads `fit_card` /
`outfit_suggestion` / `selected_item`.

---

## Error Handling

For each tool, describe the specific failure mode you're handling and what the agent does in response.

| Tool | Failure mode | Agent response |
|------|-------------|----------------|
| search_listings | No results match the query | Set `session["error"]` to a helpful message that echoes the parsed size/price and suggests trying a different description, larger size, or higher max price. Return the session early — do NOT call `suggest_outfit` or `create_fit_card`. |
| suggest_outfit | Wardrobe is empty | Not a loop-level error. The tool itself returns general styling advice for the new item (never an empty string), so the loop continues to `create_fit_card`. |
| create_fit_card | Outfit input is missing or incomplete | The tool guards against an empty/whitespace outfit and returns a descriptive message string instead of raising. The loop stores whatever string it returns in `session["fit_card"]`; the user can re-run to regenerate. |

---

## Architecture

<!-- Draw a diagram of your agent showing how the components connect:
     User input → Planning Loop → Tools (search_listings, suggest_outfit, create_fit_card)
                                                                          ↕
                                                                   State / Session
     Show what triggers each tool, how state flows between them, and where error paths branch off.
     ASCII art, a Mermaid diagram (https://mermaid.js.org/syntax/flowchart.html), or an embedded
     sketch are all fine. You'll share this diagram with an AI tool when asking it to implement
     the planning loop and each individual tool. -->

User query
    │
    ▼
Planning Loop ───────────────────────────────────────────┐
    │                                                    │
    ├─► search_listings(description, size, max_price)    │
    │       │ results=[]                                 │
    │       ├──► [ERROR] "No listings found..." → return │
    │       │                                            │
    │       │ results=[item, ...]                        │
    │       ▼                                            │
    │   Session: selected_item = results[0]              │
    │       │                                            │
    ├─► suggest_outfit(selected_item, wardrobe)          │
    │       │ wardrobe empty → general styling advice    │
    │       │ wardrobe present → specific combinations    │
    │       │ (always returns a non-empty string)         │
    │   Session: outfit_suggestion = "..."               │
    │       │                                            │
    └─► create_fit_card(outfit_suggestion, selected_item)│
            │                                            │
            │ results=[]                                 │
    │       ├──► [ERROR] "No caption could be made..." → return │
        Session: fit_card = "..."                        │
            │                                            └─ error path returns here
            ▼
        Return session
---

## AI Tool Plan

<!-- For each part of the implementation below, describe:
     - Which AI tool you plan to use (Claude, Copilot, ChatGPT, etc.)
     - What you'll give it as input (which sections of this planning.md, your agent diagram)
     - What you expect it to produce
     - How you'll verify the output matches your spec before moving on

     "I'll use AI to help me code" is not a plan.
     "I'll give Claude my Tool 1 spec (inputs, return value, failure mode) and ask it to implement
     search_listings() using load_listings() from the data loader — then test it against 3 queries
     before trusting it" is a plan. -->

**Milestone 3 — Individual tool implementations:**
I plan to use Claude and give it the Tools 1 spec with the inputs, return value and failure mode and ask it to implement search_listings with load_listing and test it with 2 queries. I then will give it Tools 2 with the inputs, return value, and failure mode and ask it to implement suggest_outfit with the results from Tool 1 and keep it persistent with the results and test. I will do the same with Tool 3
**Milestone 4 — Planning loop and state management:**
I will give Claude my planning loop and state management specs and ask it to write tests for different scenarios for each stage and results (empty, or not empty) for Tool 1, 2 and 3.

---

## A Complete Interaction (Step by Step)

Write out what a full user interaction looks like from start to finish — tool call by tool call. Use a specific example query.

**Example user query:** "I'm looking for a vintage graphic tee under $30. I mostly wear baggy jeans and chunky sneakers. What's out there and how would I style it?"

"I am looking for a lightweight jacket under $50. This jacket is for a fourth of July event, so I want to wear any combination of red, white, or blue. What can I buy and how can I style it? 
**Step 1:**
<!-- What does the agent do first? Which tool is called? With what input? -->
Calls search_listings("lightweight jacket", size="M", max_price=50.0) and returns the top 3 matches. It selects the top result: 90s Track Jacket — Navy/White Stripe.

If it returns empty, then it suggests what to try differently instead and stops. Does not continue to other steps. 

**Step 2:**
<!-- What happens next? What was returned from step 1? What tool is called now? -->
Calls suggest_outfit(outfit=<jacket>, wardrobe=<user's wardrobe>) where the <jacket> is the result of Step 1. This functions returns: "Pair this with your white ribbed tank top and baggy jeans for a 90s inspired Fourth of July look."
**Step 3:**
<!-- Continue until the full interaction is complete -->
Calls create_fit_card(outfit=<suggestion>, new_item=<jacket>) where suggestion is the result of Step 2 and jacket is the result of Step 1. It should return: "Thrifted this vintage 90s jacket just in time for Fourth of July". 
**Final output to user:**
<!-- What does the user actually see at the end? -->
