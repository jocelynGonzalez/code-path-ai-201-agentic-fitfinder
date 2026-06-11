# The Unofficial Guide — Project 1

> **How to use this template:**
> Complete each section *after* you've built and tested the corresponding part of your system.
> Do not write placeholder text — if a section isn't done yet, leave it blank and come back.
> Every section below is required for submission. One-liners will not receive full credit.

---

## Domain

<!-- What topic or category of knowledge does your system cover?
     Why is this knowledge valuable, and why is it hard to find through official channels?
     Example: "Student reviews of CS professors at [university] — useful because official
     course descriptions don't reflect teaching style, exam difficulty, or workload." -->

Student reviews of CS professors at USC - useful because the course descriptions do not include teacher rankings, style, difficulty, etc. 
---

## Document Sources

<!-- List every source you collected documents from.
     Be specific: include URLs, subreddit names, forum thread titles, or file names.
     Aim for variety — sources that together cover different subtopics or perspectives. -->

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

<!-- Describe your chunking approach with enough specificity that someone else could reproduce it.
     Include:
     - Chunk size (characters or tokens) and why that size fits your documents
     - Overlap size and why (or why not) you used overlap
     - Any preprocessing you did before chunking (e.g., stripping HTML, removing headers)
     - What your final chunk count was across all documents -->

**Chunk size:**
There was one opinion/thread per chunk. This is different depending on the source of the chunk. For RMP, there was only one review per chunk with a prefix of the prof name, course, and quality/difficulty rating. This gives each chunk enough context without adding too much noise. For Reddit, there was one comment per chunk and each chunk had prefix of the thread title and parent comment to give it enough context. For the prof USC bios, each chunk followed the structured field that is parsed since each site was unique in its format (paragraph style, resume, bullet points, etc). This is the only one that was split and had a cap of 500 characters.

**Overlap:**
The thread style data like RMP and reddit had 0 overlap since each data unit is self-contained. The USC bios had a 50 character overlap since some of them included long paragraphs.

**Why these choices fit your documents:**
Each source (RMP, REddit, or USC bios) had to have a unique solution since the data format greatly varied. There was no one general solution that would create effective chunking. The RMP and reddit strategies were most similar since I added prefixes to give each chunk enough context, but each comment was able to stand alone since they were self-contained. I did a <500 character cap for the bios to allow for the 256 token limit of the all-Mini-LM-L6-v2.

**Final chunk count:**
415 
---

## Embedding Model

<!-- Name the embedding model you used and explain your choice.
     Then answer: if you were deploying this system for real users and cost wasn't a constraint,
     what tradeoffs would you weigh in choosing a different model?
     Consider: context length limits, multilingual support, accuracy on domain-specific text,
     latency, and local vs. API-hosted. -->

**Model used:**
all-MiniLM-L6-v2 was used with the 256 token window. L2-normalized and stored with cosine measurement rather than the default. 
**Production tradeoff reflection:**
I used this model because there is no api key needed and it is free if you stay within the limits. All of the documents stay locally and the same model embeds the documents and query.

---

## Grounded Generation

<!-- Explain how your system enforces grounding — how does it prevent the LLM from answering
     beyond the retrieved documents?
     Describe both your system prompt (what instruction you gave the model) and any structural
     choices (e.g., how you formatted the context, whether you filtered low-relevance chunks).
     Do not just say "I told it to use the documents" — show the actual instruction or explain
     the mechanism. -->

**System prompt grounding instruction:**
Before the LLM is called, there is a check on the top retrieved chunk's similarity score. If it's too low (.3), then we assume that the chunk is not relevant. If the chunk is not relevant, then the app refuses the chunks and the model is never called, avoiding hallucinations. The system prompt also includes a sentence about using facts found in the context and to never use outside or prior knowledge as an added check: "Use ONLY facts found in the CONTEXT. Never use outside or prior knowledge". 
**How source attribution is surfaced in the response:**
It is generated by the application rather than the LLM because he code builds the Sources list from the chunks' metadata (numbered) and adds it after the answer as proof. Within the answer, there are source citation numbers corresponding to the source list. 
---

## Evaluation Report

<!-- Run your 5 test questions from planning.md through your system and record the results.
     Be honest — a partially accurate or inaccurate result that you explain well is more
     valuable than a suspiciously perfect result. -->

| # | Question | Expected answer | System response (summarized) | Retrieval quality | Response accuracy |
|---|----------|-----------------|------------------------------|-------------------|-------------------|
| 1 | Who is the highest ranked professor at USC? | Shahriar Shamsian | Partially relevant |  accurate | Both professors Shahriar Shamsian [1, 2] and Bill Cheng [3, 4] have perfect quality ratings of 5/5, but there are conflicting reviews for professor Shahriar Shamsian, with one review giving him a low rating of 1/5 [5]. |
| 2 | Who has industry experience in engineering management or project management? | Relevant| Accurate | | Shahriar Shamsian has extensive software development experience and has held various technical, managerial, and consulting roles in software development organizations [4]. |
| 3 | Who should I take if I am interested in cyber-physical systems? | Jyo Deshmukh | Relevant | Accurate | Based on the context, Jyo Deshmukh's research interests include the application of formal methods to reason about cyber-physical systems [1] and studying cyber-physical systems that use machine learning based components [4]. Therefore, Jyo Deshmukh may be a good professor to consider if you are interested in cyber-physical systems. |
| 4 | What professor is better liked for CSCI 570 course? | Shamsian | Partially Relevant | Accurate | Shahriar Shamsian is better liked for the CSCI 570 course, with one review giving him a quality rating of 5/5 [1] and two other reviews giving him a quality rating of 4/5 [3, 4].|
| 5 | Who has a better rating, Bill Cheng or Clifford Neuman? | Clifford Neuman | Relevant | Accurate | Clifford Neuman has a better overall RateMyProfessors rating (3.8/5) compared to Bill Cheng (3.3/5) [1, 2]. |

**Retrieval quality:** Relevant / Partially relevant / Off-target  
**Response accuracy:** Accurate / Partially accurate / Inaccurate

---

## Failure Case Analysis

<!-- Identify at least one question where retrieval or generation did not work as expected.
     Write a specific explanation of *why* it failed, tied to a part of the pipeline.

     "The answer was wrong" is not an explanation.

     "The relevant information was split across a chunk boundary, so retrieval returned
     only half the context — the model didn't have enough to answer correctly" is an explanation.

     "The embedding model treated the professor's nickname as out-of-vocabulary and returned
     results from an unrelated review" is an explanation. -->

**Question that failed:**
Who is the highest ranked professor at USC?
**What the system returned:**
Both professors Shahriar Shamsian [1, 2] and Bill Cheng [3, 4] have perfect quality ratings of 5/5, but there are conflicting reviews for professor Shahriar Shamsian, with one review giving him a low rating of 1/5 [5]. 
**Root cause (tied to a specific pipeline stage):**
The answer was technically correct, but the chunks retrieved created a bias. The RAG model does not understand that the amount of reviews could skew results. Saying that "there are conflicting reviews for professor Shariar..." is true, but as humans, we can conclude that the likelihood of Shahriar having conflicting results is high since Shahriar has significantly more reviews. We would only consider the average ranking.
**What you would change to fix it:**
I would set some sort of bias to weigh average rankings higher rather than individual reviews that are retrieved. 
---

## Spec Reflection

<!-- Reflect on how planning.md shaped your implementation.
     Answer both questions with at least 2–3 sentences each. -->

**One way the spec helped you during implementation:**
My spec helped me have a clear and concise game plan for implementation. It was helpful for me, and in turn AI, to follow a step-by-step process of the plan rather than a long description of what I was looking for it to build. It helped me catch errors along the way and retrace steps.

**One way your implementation diverged from the spec, and why:**
The web scraping and data format diverged from the original spec as Claude had more effective ways to clean and format the data that I did not think about. During web scraping, it kept in mind that the data will be chunked, so it placed each thread in chunkable formats and excluded affirmations that would only create more noise.

---

## AI Usage

<!-- Describe at least 2 specific instances where you used an AI tool during this project.
     For each: what did you give the AI as input, what did it produce, and what did you
     change, override, or direct differently?

     "I used Claude to help me code" is not sufficient.
     "I gave Claude my Chunking Strategy section from planning.md and asked it to implement
     chunk_text(). It returned a function using a fixed character split. I overrode the
     chunk size from 500 to 200 because my documents are short reviews, not long guides." -->

**Instance 1**

- *What I gave the AI:* I gave Claude the instruction to create web scrapers for Rate my professor, reddit, and USC official professor biography pages to get the data and use for this RAG model project.
- *What it produced:* It returned a general web scraper that would not return the data that would be useful for this project.
- *What I changed or overrode:* I then gave Claude the specific links and explained how I wanted the data to be returned. After a few iterations and some manual fixes, it gave me a good result although I had to manually give it some Reddit threads to put it in the data format I was looking for. Throughout the iterations, I asked it to explain to me what it was doing and why it was doing it for my learning. Through this, I learned that affirmative statements should be cleaned out of the data chunks since they only provide noise.

**Instance 2**

- *What I gave the AI:* Before implementing the web scraper and getting the data as documents, I gave Claude my planning.md with the chunk plan and asked it if it would be appropriate for RMP, Reddit, and USC biography data. 
- *What it produced:* It gave me a few suggestions for how to implement chunking for each type of website and had me separate out the plan for each type.
- *What I changed or overrode:* Once the web scraper was implemented with a different data format that was new to me, I asked it again if the original chunking method would fit this data and why. It changed the original chunking strategy to better suite the new data format and explained that the data format was already chunked and should make retrieval easier. 
