# CareerAI — Project Viva Framework

## 1. STAR — Tell Your Project Story

**Use when they ask:**
*"Tell me about your project."*

### S — Situation

What problem were you solving?

* Students have to search through hundreds of internship listings.
* Generic job portals don't properly understand a student's **skills, experience, projects, and career interests**.
* Students also don't know **why** a particular internship is suitable or what skills they are missing.

### T — Task

What were you responsible for?

* Build an AI-driven internship recommendation system.
* Collect and process internship data from multiple sources.
* Analyze a student's resume and skills.
* Generate personalized internship recommendations.
* Make recommendations explainable and personalized based on user behavior.

### A — Action

What did you build, decide, or fix?

**This is the most important part.**

* Built a **multi-source scraping pipeline** for Internshala, Unstop and Shine.
* Added cleaning and **SHA256-based deduplication**.
* Built skill extraction using:

  * Rule/keyword extraction
  * Skill aliases/normalization
  * LLM fallback
* Converted resumes and internships into **384-dimensional embeddings** using `all-MiniLM-L6-v2`.
* Stored embeddings directly in **PostgreSQL + pgvector**.
* Built a recommendation engine using **5 signals**:

  * Semantic similarity — 30%
  * Skill coverage — 25%
  * Skill depth — 20%
  * Domain alignment — 15%
  * Seniority alignment — 10%
* Added behavior personalization using views, clicks, saves, applications and dismissals.
* Built a **70% resume + 30% behavior hybrid vector**.
* Added grounded LLM explanations so the LLM cannot invent skills.
* Added deterministic fallbacks when the LLM fails.
* Built a separate **Scout → Analyst → Coach multi-agent orchestrator**.
* Added resume analysis, skill-gap analysis, interview preparation, LinkedIn analysis and application tracking.

### R — Result

What was the outcome?

* The system produces personalized internship recommendations instead of simple keyword matching.
* Recommendations consider both the student's **profile and behavior**.
* Students can see matched and missing skills.
* The system has fallback mechanisms when AI services fail.
* The current implementation includes the recommendation engine, behavior loop, multi-agent orchestration and evaluation infrastructure.

**Important:** Don't claim Phase 5 learned ranking, mobile app, A/B testing, or blocked scrapers as implemented. They are future/blocked items.

---

# 2. PREP — Explain Technical Decisions

**Use when they ask:**
*"Why did you use X?"*

### PostgreSQL + pgvector

**P — Point:**
We chose PostgreSQL with pgvector for storing and searching embeddings.

**R — Reason:**
We wanted vector search and relational data in the same database.

**E — Evidence:**
Internships, resumes, users and recommendations already require relational queries and filtering.

**P — Point:**
So pgvector lets us perform semantic similarity while keeping everything in one database.

---

### `all-MiniLM-L6-v2`

**P — Point:**
We used `all-MiniLM-L6-v2` for embeddings.

**R — Reason:**
It provides compact 384-dimensional sentence embeddings suitable for semantic matching.

**E — Evidence:**
Both resumes and internship information can be represented in the same vector space.

**P — Point:**
This allows us to compare users and internships using cosine similarity.

---

### Why cosine similarity?

**P — Point:**
We use cosine similarity to compare embeddings.

**R — Reason:**
We care about the semantic direction of the vectors rather than their magnitude.

**E — Evidence:**
pgvector provides the `<=>` distance operator, which we use for similarity-based retrieval.

**P — Point:**
Therefore, semantically similar resumes and internships can be retrieved even when their wording differs.

---

### Why 5-signal scoring instead of only similarity?

**P — Point:**
We don't rely only on embedding similarity.

**R — Reason:**
Semantic similarity alone may not accurately represent skill coverage, experience level or domain compatibility.

**E — Evidence:**
We combine semantic similarity with skill coverage, skill depth, domain and seniority.

**P — Point:**
This produces a more meaningful ranking.

---

### Why separate `match_percentage` and `ranking_score`?

**P — Point:**
They represent two different purposes.

**R — Reason:**
The displayed match percentage should remain understandable and truthful, while ranking can use more signals.

**E — Evidence:**
`match_percentage` is based on skill coverage, while `ranking_score` combines the five signals plus behavior boost.

**P — Point:**
So the user sees a transparent skill-based percentage while the system uses a richer score internally. This distinction is specifically identified as a likely viva question.

---

### Why use LLM as a fallback for skill extraction?

**P — Point:**
Rule-based extraction is the first layer and the LLM is a fallback.

**R — Reason:**
Using an LLM for every internship would increase cost, latency and unpredictability.

**E — Evidence:**
The system first uses keyword/alias-based extraction and invokes the LLM when the extracted result is insufficient for a technical job.

**P — Point:**
This gives us a balance between deterministic processing and semantic understanding.

---

# 3. PROBLEM + APPROACH → TRADE-OFF

**Use for architecture or technology questions.**

### Example: Recommendation System

**Problem:**
Simple keyword matching cannot properly understand semantic similarity or different levels of skill relevance.

**Approaches considered:**

→ Keyword matching only
→ Embedding similarity only
→ Hybrid scoring

**Chosen:**
Hybrid recommendation using embeddings + skill analysis + domain + seniority + behavior.

**Why:**
It combines semantic understanding with deterministic, explainable signals.

**Trade-off:**
The system is more complex than simple keyword matching and has hardcoded weights that would eventually need learning/tuning.

---

### Example: Vector Database

**Problem:**
We need semantic search over internship and resume embeddings.

**Approaches:**

→ Separate vector database
→ PostgreSQL + pgvector

**Chosen:**
PostgreSQL + pgvector.

**Why:**
Our application already needs relational queries, joins, filters and transactions.

**Trade-off:**
A specialized vector database could provide more advanced vector-search capabilities at very large scale, but PostgreSQL keeps the current architecture simpler.

---

### Example: LLM Explanations

**Problem:**
LLMs can hallucinate skills when explaining recommendations.

**Approach:**

→ Let the LLM freely generate an explanation
→ Give it deterministic matched/missing skills and validate its output

**Chosen:**
Grounded generation + validation + fallback.

**Trade-off:**
The explanation is less flexible, but it is much safer and more trustworthy.

The actual implementation follows **cache → LLM → validation → fallback**.

---

# 4. ARCHITECTURE → FLOW + FAILURE

**Use when they go deeper technically.**

## Architecture

```text
Internshala / Unstop / Shine
            ↓
       Scraper Layer
            ↓
     Clean + Deduplicate
            ↓
      Skill Extraction
            ↓
       Embedding Model
            ↓
 PostgreSQL + pgvector
            ↓
   Recommendation Engine
            ↓
        Top Matches
            ↓
        React Frontend
```

User behavior also flows back into the system:

```text
View / Click / Save / Apply / Dismiss
                ↓
       Interaction Events
                ↓
        Behavior Vector
                ↓
       Hybrid User Vector
                ↓
       Better Retrieval
```

## Flow

When a user uploads a resume:

```text
Resume Upload
     ↓
Storage
     ↓
Text Extraction
     ↓
Skill / Experience Analysis
     ↓
Resume Embedding
     ↓
Recommendation Refresh
     ↓
Internship Retrieval
     ↓
5-Signal Scoring
     ↓
Ranking
     ↓
Personalized Recommendations
```

## Failure

**What if the LLM fails?**

→ Check cache
→ Try LLM
→ Validate response
→ If LLM fails/invalid → deterministic fallback

**What if a user dismisses a job?**

→ Event is recorded
→ Job is hard-excluded from future candidate retrieval
→ Dismissal also contributes negatively to the behavior vector

**What if there is no behavior history?**

→ System relies on the resume embedding.

**What if scraping fails?**

→ Scheduler uses retry/backoff and locking mechanisms.

The report confirms the scraper uses a 24-hour schedule with retry/backoff and misfire recovery.

---

# 5. OWNERSHIP — Know What YOU Did

**Use when they ask:**
*"What was your contribution?"*

Be ready to explain these technically:

### My Core Contribution

**1. Recommendation Engine**

* Designed the matching approach.
* Worked with semantic similarity.
* Implemented the 5-signal scoring logic.
* Worked with skill coverage and ranking.

**2. Personalization**

* Added interaction tracking.
* Designed the behavior vector.
* Implemented the 70/30 resume-behavior hybrid.

**3. AI Integration**

* Integrated embeddings.
* Integrated Groq LLM.
* Added grounded explanations and deterministic fallbacks.

**4. Data Pipeline**

* Worked with multi-source scraping.
* Cleaning and deduplication.
* Skill extraction and embedding pipeline.

**5. Architecture**

* Worked with PostgreSQL + pgvector.
* Integrated recommendation, resume and behavior pipelines.
* Worked with the multi-agent orchestrator.

### Golden Rule

**Never say:**

> "I built everything."

Instead say:

> "My main technical contribution was the recommendation and personalization pipeline. I worked on the semantic matching, multi-signal scoring, behavior-based personalization and the AI explanation layer."

Then be prepared to explain **exactly how each one works**.

---

# Final Viva Rule

For **every important component**, prepare these 5 questions:

### What?

What technology/approach did you use?

### Why?

Why did you choose it?

### Alternative?

What else could you have used?

### Trade-off?

What did you sacrifice by choosing it?

### Improve?

What would you change in the next version?

---

## Your 10 Must-Know Decisions

1. **Why pgvector instead of a separate vector DB?**
2. **Why `all-MiniLM-L6-v2`?**
3. **Why cosine similarity?**
4. **Why 5-signal scoring instead of only embeddings?**
5. **Why separate `match_percentage` and `ranking_score`?**
6. **Why rule-based skill extraction + LLM fallback?**
7. **Why 70% resume + 30% behavior?**
8. **How do you prevent LLM hallucination?**
9. **Why is the multi-agent orchestrator separate from recommendation ranking?**
10. **What is implemented now vs what is future work?**

### Most important warning

**Do NOT call the entire recommendation engine a "multi-agent AI system."**

The `JobAnalysisAgent`, `MatchScoringAgent` and `BehaviorProfileBuilder` are deterministic Python components. The actual LLM-based multi-agent orchestration is **Scout → Analyst → Coach**, and it is separate from the recommendation ranking pipeline.

If you can confidently answer the **10 decisions + STAR + architecture flow**, you don't need to memorize Claude's 500+ lines of technical inventory.
