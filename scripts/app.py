"""Milestone 5 — grounded generation + Gradio interface.

Flow:  question -> retrieve(k) -> build numbered context -> Groq LLM (strict
       grounding prompt) -> answer + PROGRAMMATICALLY appended source list.

Two design requirements drive this file:

  1. Grounding is ENFORCED, not suggested:
       - structural gate: if the best retrieved chunk is below MIN_SIMILARITY
         we never even call the LLM — we return a fixed refusal. The model
         cannot answer from outside knowledge because we don't ask it to.
       - prompt rules: answer ONLY from the numbered context, cite [n] inline,
         and emit a fixed refusal string when the context is insufficient.
       - temperature=0 to minimise improvisation.

  2. Source attribution is GUARANTEED by code, not by the LLM:
       - the Sources list is built here from the retrieved chunks' metadata and
         appended after the model's answer. The model is explicitly told NOT to
         write its own sources section, so attribution can never be forgotten,
         hallucinated, or mis-numbered.

Run `python scripts/app.py` to launch the Gradio UI, or
`python scripts/app.py --query "..."` for a one-shot CLI answer.
"""

from __future__ import annotations

import argparse
import os

from dotenv import load_dotenv

from rag_index import retrieve, TOP_K

load_dotenv()  # reads GROQ_API_KEY from .env

# Groq's current general-purpose model. Swap if Groq deprecates it.
GROQ_MODEL = "llama-3.3-70b-versatile"

# If the closest chunk is less similar than this, we treat the corpus as having
# no answer and refuse outright (structural grounding gate).
MIN_SIMILARITY = 0.30

REFUSAL = "I don't have enough information in the retrieved sources to answer that."

SYSTEM_PROMPT = """You are a factual assistant answering questions about university computer-science professors, using ONLY the numbered CONTEXT provided in the user message.

Follow these rules exactly:
1. Use ONLY facts found in the CONTEXT. Never use outside or prior knowledge.
2. Support every factual claim with a bracketed citation matching the context number it came from, e.g. "Shamsian is praised for clear lectures [2]."
3. If the CONTEXT does not contain enough information to answer the question, reply with EXACTLY this sentence and nothing else: "{refusal}"
4. Do not invent professors, ratings, courses, quotes, or numbers that are not in the CONTEXT.
5. Do NOT write your own "Sources" or "References" section — a verified source list is appended automatically. End your reply after the answer text.
Keep the answer concise and directly responsive to the question.""".format(
    refusal=REFUSAL
)


# --------------------------------------------------------------------------- #
# Context + source construction (the programmatic-attribution layer)
# --------------------------------------------------------------------------- #
def build_context(hits: list[dict]) -> str:
    """Render retrieved chunks as a numbered context block for the prompt.

    The number here is the SAME number used in the appended source list, so the
    LLM's inline [n] citations line up with the sources the user sees.
    """
    blocks = []
    for i, hit in enumerate(hits, 1):
        blocks.append(f"[{i}] {hit['text']}")
    return "\n\n".join(blocks)


def describe_source(meta: dict) -> str:
    """Human-readable source label built from chunk metadata."""
    stype = meta.get("source_type")
    url = meta.get("url", "")
    if stype == "rmp":
        return f"RateMyProfessors — {meta.get('professor', 'Unknown')} ({url})"
    if stype == "bio":
        return f"USC Viterbi faculty bio — {meta.get('professor', 'Unknown')} ({url})"
    if stype == "reddit":
        return f"Reddit r/{meta.get('subreddit','?')} — \"{meta.get('thread_title','')}\" ({url})"
    return url or stype or "Unknown source"


def format_sources(hits: list[dict]) -> str:
    """Build the Sources markdown from retrieved metadata — never from the LLM.

    Numbers match build_context() so a claim cited [3] maps to source 3 here.
    """
    lines = ["**Sources:**"]
    for i, hit in enumerate(hits, 1):
        lines.append(f"{i}. {describe_source(hit['metadata'])} — similarity {hit['similarity']}")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Generation
# --------------------------------------------------------------------------- #
def _groq_client():
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key or api_key == "your_key_here":
        raise RuntimeError(
            "GROQ_API_KEY is not set. Copy .env.example to .env and add your key "
            "(free at https://console.groq.com)."
        )
    from groq import Groq

    return Groq(api_key=api_key)


def answer_question(query: str, k: int = TOP_K) -> str:
    """Retrieve, generate a grounded answer, and append guaranteed sources."""
    query = (query or "").strip()
    if not query:
        return "Please enter a question."

    hits = retrieve(query, k=k)

    # Structural grounding gate: no sufficiently relevant context -> refuse,
    # without calling the LLM at all.
    if not hits or hits[0]["similarity"] < MIN_SIMILARITY:
        return REFUSAL

    context = build_context(hits)
    user_message = f"CONTEXT:\n{context}\n\nQUESTION: {query}"

    client = _groq_client()
    completion = client.chat.completions.create(
        model=GROQ_MODEL,
        temperature=0,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ],
    )
    answer = completion.choices[0].message.content.strip()

    # If the model refused, don't tack sources onto a non-answer.
    if answer == REFUSAL:
        return REFUSAL

    # Programmatic attribution: sources are appended by us, guaranteed present.
    return f"{answer}\n\n{format_sources(hits)}"


# --------------------------------------------------------------------------- #
# Gradio interface
# --------------------------------------------------------------------------- #
EXAMPLES = [
    "Who is the highest rated professor?",
    "Which professor is better liked for CSCI 570?",
    "Who should I take if I'm interested in cyber-physical systems?",
    "Who has a better rating, Bill Cheng or Clifford Neuman?",
]


def launch_ui() -> None:
    import gradio as gr

    with gr.Blocks(title="The Unofficial Guide — CS Professors") as demo:
        gr.Markdown(
            "# The Unofficial Guide\n"
            "Ask about USC/NEU CS professors. Answers are grounded in scraped "
            "RateMyProfessors reviews, USC bios, and Reddit threads — with sources."
        )
        with gr.Row():
            question = gr.Textbox(
                label="Your question", placeholder="e.g. Which professor is best for CSCI 570?", scale=4
            )
            k_slider = gr.Slider(1, 10, value=TOP_K, step=1, label="Sources to retrieve (k)", scale=1)
        ask_btn = gr.Button("Ask", variant="primary")
        answer = gr.Markdown(label="Answer")

        ask_btn.click(fn=answer_question, inputs=[question, k_slider], outputs=answer)
        question.submit(fn=answer_question, inputs=[question, k_slider], outputs=answer)
        gr.Examples(examples=EXAMPLES, inputs=question)

    demo.launch()


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
def main() -> int:
    parser = argparse.ArgumentParser(description="Grounded Q&A over the professor corpus.")
    parser.add_argument("--query", help="Ask one question from the CLI and exit.")
    parser.add_argument("-k", type=int, default=TOP_K, help="Number of chunks to retrieve.")
    args = parser.parse_args()

    if args.query:
        print(answer_question(args.query, k=args.k))
    else:
        launch_ui()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
