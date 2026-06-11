# Project 1 Planning: The Unofficial Guide

> Write this document before you write any pipeline code.
> Your spec and architecture diagram are what you'll use to direct AI tools (Claude, Copilot, etc.) to generate your implementation — the more specific they are, the more useful the generated code will be.
> Update the Retrieval Approach and Chunking Strategy sections if you change your approach during implementation.
> Update this file before starting any stretch features.

---

## Domain

<!-- What domain did you choose? Why is this knowledge valuable and hard to find through official channels? -->

---

I chose Computer Science Professor reviews and biographies to gather information on what professors would suit students. This information is spread-out and makes course selection time consuming as students need to shift through multiple websites to get a clear overview of a professor. 

## Documents

<!-- List your specific sources: URLs, subreddit names, forum threads, or file descriptions.
     Aim for at least 10 sources that together cover different subtopics or perspectives within your domain. -->

| # | Source | Type | URL or file path |
|---|--------|------|-----------------|
| 1 | RMP for Shahriar Shamsian | RMP | https://www.ratemyprofessors.com/professor/1279784 |
| 2 | RMP for Vatsal Sharan | RMP | https://www.ratemyprofessors.com/professor/2815923 |
| 3 | Reddit Mate Szabo Vs Shariar Shamsian for CSCI 570 | Reddit thread | https://www.reddit.com/r/USC/comments/1grei9a/mate_szabo_vs_shahriar_shamsian_for_csci_570/ |
| 4 | RMP Bill Cheng | RMP | https://www.ratemyprofessors.com/professor/913088 |
| 5 | RMP Clifford Neuman | RMP | https://www.ratemyprofessors.com/professor/1184968 |
| 6 | Shahriar Shamsian Biography | USC Biography| https://viterbi.usc.edu/directory/faculty/Shamsian/Shahriar |
| 7 | Vatsal Sharan Biography | USC Biography | https://viterbi.usc.edu/directory/faculty/Sharan/Vatsal |
| 8 | RMP for Jyotirmoy Deshmukh| RMP | https://www.ratemyprofessors.com/professor/2582748 |
| 9 | Jyotirmoy Deshmukh Biography | USC Biography | https://viterbi.usc.edu/directory/faculty/Deshmukh/Jyotirmoy |
| 10 | Reddit Xiang Ren | Reddit thread| https://www.reddit.com/r/NEU/comments/1opfx6s/hows_computer_systems_cs5600_with_prof_xiang_ren/ |

---

## Chunking Strategy

<!-- How will you split documents into chunks?
     State your chunk size (in tokens or characters), overlap size, and explain why those
     numbers fit the structure of your documents.
     A review-heavy corpus warrants different chunking than a long FAQ. -->

**Chunk size:**
for RMP: 1 full review per chunk with a max of 600 characters with 0 overlap since they will already be broken up by reviews. 

Edits: prepend prof name + class + rating so a bare comment like "easy A" is attributable.

reddit threads: 

old solution not using: one comment per chunk with a max of 600 characters and a overlap of 1 sentence since these are also broken up by individual comments.

Edit: After completing the documents and re-evaluating the possible chunks, some of the chunks would have only gotten replies like "Yes!" without any context which would cause a lot of noise or unattributle chunks. The fix is to prepend thread title with the parent comment as context and drop pure-acknowledgment comments. The 600 cap never fires (longest comment is 383 chars).
The 1-sentence overlap is inapplicable — overlap only matters when you split a long text, and you never split a comment. This should be removed, not left next to the new note.

biographies: the sstructure greatly varies as some are full paragraphs while others are broken in sections like a resume. i would follow 256-tok truncation and chunk by field; bios ≤500c/50 overlap
 
---

## Retrieval Approach

<!-- Which embedding model are you using (e.g., all-MiniLM-L6-v2 via sentence-transformers)?
     How many chunks will you retrieve per query (top-k)?
     If you were deploying this for real users and cost wasn't a constraint, what tradeoffs
     would you weigh in choosing a different embedding model — context length, multilingual
     support, accuracy on domain-specific text, latency? -->

**Embedding model:**
I will use the all-MiniLM-L6-v2 via sentence transformers 
**Top-k:**
i will do k=5 to get perspectives from multiple sources
**Production tradeoff reflection:**
The embodding model will fit into all my chunk types with the 256 token window. having a 5 chunks per query will be enough to get perspectives/comments from multiple sources without having weakly relevant content.
---

## Evaluation Plan

<!-- List your 5 test questions with their expected correct answers.
     Questions should be specific enough that you can judge whether the system's response
     is right or wrong. "What are good dining halls?" is too vague.
     "What do students say about wait times at [dining hall name] during lunch?" is testable. -->

| # | Question | Expected answer |
|---|----------|-----------------|
| 1 | Who is the highest ranked professor at USC? | Shahriar Shamsian |
| 2 | Who has industry experience in engineering management or project management? | Shahriar Shamsian |
| 3 | Who should I take if I am interested in cyber-physical systems?| Jyo Deshmukh |
| 4 | What professor is better liked for CSCI 570 course? | Shamsian |
| 5 | Who has a better rating, Bill Cheng or Clifford Neuman?| Clifford Neuman |

---

## Anticipated Challenges

<!-- What could go wrong? Name at least two specific risks with reasoning.
     Consider: noisy or inconsistent documents, missing source attribution, off-topic
     retrieval, chunks that split key information across boundaries. -->

1. The fragments from the boudary splits could affect the results. if there is a splitting at a wrong point, the model could misrepresent the opinion.

2. There is no ranking of source truth, meaning that a professor with only 3 reviews, 2 being bad, will appear to be a worse professor than someone that has 50 but a lower average. 

---

## Architecture

<!-- Draw a diagram of your pipeline showing the five stages:
     Document Ingestion → Chunking → Embedding + Vector Store → Retrieval → Generation
     Label each stage with the tool or library you're using.
     You can use ASCII art, a Mermaid diagram, or embed a sketch as an image.
     You'll use this diagram as context when prompting AI tools to implement each stage. -->k

```
!Sketch(./images/IMG_7345.jpeg)

Sketch is found under the images folder.
---

## AI Tool Plan

<!-- For each part of the pipeline below, describe:
     - Which AI tool you plan to use (Claude, Copilot, ChatGPT, etc.)
     - What you'll give it as input (which sections of this planning.md, which requirements)
     - What you expect it to produce
     - How you'll verify the output matches your spec

     "I'll use AI to help me code" is not a plan.
     "I'll give Claude my Chunking Strategy section and ask it to implement chunk_text()
     with my specified chunk size and overlap" is a plan. -->

**Milestone 3 — Ingestion and chunking:**
I will give claude an example of each type of source so that it can help me make an implementation to effectively ingest each type of data from the website sources. A rag_index.py ingestion module with parsers for each source that will match my spc. I can spot check a few chunks of each type against the original source page.

**Milestone 4 — Embedding and retrieval:**
I will use Claude and give it my retrieval approach section and the chunk format. I expect some code will be outputed that embeds the chunks with the model given, stores them correctly and uses a retrieve function. I can run my questions and see how relevant the answer is.
**Milestone 5 — Generation and interface:**
I will give Claude my grounding plan with my specified relevance threshold and use the "use Only facts in context..." prompt and specify to use app-built numbered source citations. I am expecting an app.py that will ingest the question, retrieve it, and applies the threshold gate. i will run the questions i previously created and confirm answers with citations. i will also stress test it with a question it should not have knowledge about. 