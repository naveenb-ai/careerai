# CareerAI — Phase-II Zeroth Review: Copy-Paste Slide Content

Use the uploaded Phase-II sample template’s design, footer, department name, guide block, and date style. Replace only the text below. Keep the architecture/flowchart slides visual rather than paragraph-heavy.

---

## Slide 1 — Title Slide

**DEPARTMENT OF COMPUTER SCIENCE AND ENGINEERING WITH SPECIALIZATION IN ARTIFICIAL INTELLIGENCE**

**PROJECT PHASE-II ZEROTH REVIEW**

**CareerAI: Semantic Internship Recommendation via Dense Vector Retrieval, Taxonomy-Guided Skill Extraction, and Grounded LLM Explanations**

**PROJECT STUDENTS**  
Naveen B — 43731088  
Prasanna Vignesh J — 43731095  
Usama Abdurrahman — [Add register number]

**GUIDE**  
Dr. A. Annie Micheal  
[Add designation]

School of Computing — CSE  
[Presentation Date]

---

## Slide 2 — Agenda

1. Abstract  
2. Objectives  
3. Literature Survey  
4. Identified Research Gap  
5. Proposed System  
6. Implementation Progress  
7. Evaluation Plan and Preliminary Results  
8. Research Paper / Publication Status  
9. Phase-II Assurance and Next Steps

---

## Slide 3 — Abstract

Online internship portals contain large numbers of unstructured listings, making it difficult for students to identify opportunities that match their skills, domain interests, and experience level. CareerAI is an AI-assisted internship recommendation platform that combines dense semantic retrieval with interpretable multi-signal ranking. The system extracts and normalizes candidate skills from resumes, retrieves relevant internships using sentence-transformer embeddings and pgvector, and re-ranks the retrieved jobs using semantic similarity, skill coverage, proficiency depth, domain alignment, and seniority fit. A grounded explanation layer generates recommendation reasons only from verified matched and missing skills, with deterministic fallbacks when LLM output is unavailable or invalid. The proposed work aims to make internship discovery more relevant, explainable, and reliable for early-career students.

---

## Slide 4 — Objectives

- Develop a semantic internship retrieval system that reduces keyword-mismatch problems in traditional job portals.
- Extract technical skills from resumes and internship descriptions, then normalize aliases such as “ReactJS” and “React.js” into canonical skills.
- Rank retrieved internships using a transparent five-signal composite scoring model.
- Provide grounded “why this matches” explanations and skill-gap guidance without allowing unsupported LLM claims.
- Maintain recommendation quality by excluding verified closed or inactive internship listings from recommendation results.

---

## Slide 5 — Literature Survey (1/4): Internship and Job Recommendation

| Author / Venue | Work | Method | Limitation Addressed by CareerAI |
|---|---|---|---|
| Geethanjali et al., ICSSS 2025 | AI-Based Internship Recommendation System | TF-IDF / skill-overlap matching with Gemini refinement | Sparse lexical matching misses semantically equivalent skills |
| Khider, Meziane & Hammoudi, NLPIR 2024 | Job Recommender System Using Hybrid Techniques | Hybrid recommendation methods | Limited support for sparse, early-career user profiles |
| Lavi, Medentsiy & Graus, RecSys in HR 2021 | conSultantBERT | Fine-tuned Siamese SBERT for job–candidate matching | Domain-specific training requires large labeled datasets |

**Inference:** Internship matching needs semantic understanding, but should remain practical for cold-start student profiles.

---

## Slide 6 — Literature Survey (2/4): Dense Retrieval and Ranking

| Author / Venue | Work | Method | Limitation Addressed by CareerAI |
|---|---|---|---|
| Reimers & Gurevych, EMNLP 2019 | Sentence-BERT | Siamese sentence embeddings for semantic similarity | Generic similarity alone does not verify skill coverage |
| Karpukhin et al., EMNLP 2020 | Dense Passage Retrieval | Dual-encoder dense retrieval | Retrieval must be followed by domain-aware ranking |
| Al Awad & Omar, IJERT 2024 | Semantic Retrieval and Explainable AI for Job Recommendation | Semantic retrieval with explainability | Requires transparent ranking criteria for students |

**Inference:** Dense retrieval is effective for vocabulary mismatch; a second-stage ranker is needed to prioritize true qualification fit.

---

## Slide 7 — Literature Survey (3/4): Skill Extraction and Normalization

| Author / Venue | Work | Method | Limitation Addressed by CareerAI |
|---|---|---|---|
| Herandi et al., 2024 | Skill-LLM | LLM-based skill extraction | Raw extraction can include inconsistent or invalid skill names |
| Kesim & Deliahmetoglu, SIU 2023 | Named Entity Recognition in Resumes | Transformer-based resume entity recognition | Resume formats and skill wording vary widely |
| CareerAI approach | Taxonomy-guided extraction | LLM extraction + canonical taxonomy + regex fallback | Produces normalized skills for downstream matching |

**Inference:** A constrained extraction pipeline is more suitable than unconstrained text generation for reliable matching.

---

## Slide 8 — Literature Survey (4/4): Explainability and Evaluation

| Author / Venue | Work | Method | Limitation Addressed by CareerAI |
|---|---|---|---|
| Luo et al., 2024 | LLMXRec | LLM-supported explainable recommendation | Explanations can become disconnected from retrieved evidence |
| Gao et al., 2023 | Chat-REC | Conversational, explainable recommendation | Generated rationales may hallucinate user skills |
| Herlocker et al., ACM TOIS 2004 | Evaluating Collaborative Filtering Recommender Systems | Offline recommender-system evaluation metrics | Metrics must use independent relevance judgments |

**Inference:** CareerAI uses validation rules so explanations can mention only verified matched or missing skills.

**Reference note:** The uploaded paper contains 11 cited works. If the review panel requires 12 literature references, add one additional verified paper with author, venue, title, and DOI before finalizing the slide.

---

## Slide 9 — Identified Research Gap

**Existing limitations**

- Keyword and TF-IDF systems fail when resumes and job descriptions use different words for related skills.
- Dense similarity alone may rank jobs with generic textual similarity rather than true technical qualification fit.
- Raw LLM-based resume parsing and explanations can introduce unsupported skills or recommendations.
- Early-career candidates have limited interaction history, making collaborative filtering less useful during cold start.

**CareerAI response**

A two-stage, explainable recommendation pipeline: dense retrieval for semantic recall, five-signal re-ranking for qualification fit, taxonomy normalization for skill consistency, and schema-validated explanations for reliability.

---

## Slide 10 — Proposed System: End-to-End Workflow

**Use a horizontal process diagram with the following labels:**

1. **Internship Ingestion**  
   Multi-source internship collection → cleaning → deduplication → active-listing verification

2. **Offline Indexing**  
   Internship text + normalized skills → `all-MiniLM-L6-v2` embeddings → PostgreSQL + pgvector index

3. **Candidate Processing**  
   Resume upload → text extraction → skill extraction → taxonomy normalization → candidate embedding

4. **Candidate Retrieval**  
   Top-50 semantically related internships retrieved using cosine similarity

5. **Composite Re-Ranking**  
   Five signals calculate the final recommendation order

6. **Grounded Explanation**  
   Verified matched skills + missing skills → validated explanation or deterministic fallback

7. **Ranked Output**  
   Top internship recommendations with match information, reasons, and skill-gap guidance

---

## Slide 11 — Proposed System: Five-Signal Composite Ranker

**Final ranking score**

`S(u, j) = 0.30 × Semantic Similarity + 0.25 × Skill Coverage + 0.20 × Proficiency Depth + 0.15 × Domain Alignment + 0.10 × Seniority Fit`

| Signal | Meaning |
|---|---|
| Semantic Similarity | Measures contextual similarity between candidate profile and internship description |
| Skill Coverage | Measures how many required internship skills are present in the candidate profile |
| Proficiency Depth | Rewards relevant experience or project depth in the target domain |
| Domain Alignment | Checks whether candidate and internship belong to compatible domains |
| Seniority Fit | Penalizes mismatch between entry-level candidates and higher-seniority roles |

**Why this design?** Dense retrieval improves recall; symbolic skill and profile signals make the final ranking interpretable and job-specific.

---

## Slide 12 — Proposed System: Grounded Explainable AI

**Problem:** An unconstrained LLM may invent skills or provide generic reasons that are not supported by a student’s resume.

**CareerAI guardrail flow**

Verified matched skills + verified missing skills + internship title  
→ LLM generates structured JSON explanation  
→ Pydantic schema validation  
→ membership validation against verified skill lists  
→ valid explanation is returned; otherwise, deterministic fallback is returned.

**System guarantee:** The explanation module does not modify the calculated match score and does not claim skills outside the verified input sets.

---

## Slide 13 — Implementation Progress

| Module | Current Implementation Status |
|---|---|
| Web application | React + TypeScript frontend with FastAPI backend |
| Data layer | PostgreSQL with pgvector, SQLAlchemy, and Alembic migrations |
| Resume processing | PDF text extraction and structured skill extraction pipeline |
| Semantic retrieval | Sentence-transformer embeddings with pgvector cosine search |
| Ranking engine | Multi-signal score computation and top-K re-ranking |
| Explainability | LLM JSON generation with validation and fallback templates |
| Internship freshness | Soft-retirement of listings confirmed closed or inactive |
| Evaluation artifacts | Ground-truth files, evaluation scripts, and saved reports maintained in repository |

**Current LLM configuration:** Groq-hosted `meta-llama/llama-4-scout-17b-16e-instruct` is used in the current codebase. Update the manuscript before future submission because it still states LLaMA 3.1.

---

## Slide 14 — Evaluation Plan and Preliminary Evidence

**Skill extraction evaluation**

- Annotated benchmark: 24 internship/profile cases
- Reported saved run: Precision 0.968, Recall 0.901, Macro-F1 0.930
- Evaluation uses a taxonomy-normalized gold set

**Recommendation evaluation artifacts**

- Human-labeled file: 55 labeled recommendation pairs across 6 recorded user profiles
- Metrics implemented: Precision@K, nDCG@K, Average Precision / MAP@K, and MRR
- Latency snapshot: mean 2.183 s, median 1.784 s, P95 9.011 s across 18 runs

**Important research-quality note:** Recommendation labels and baseline comparisons require further cleanup before they can support a final publication claim: duplicate/incomplete profiles, single-annotator provenance, and unequal TF-IDF coverage were found during the reproducibility audit.

---

## Slide 15 — Research Paper / Publication Status

**Paper title**  
*CareerAI: Semantic Internship Recommendation via Dense Vector Retrieval, Taxonomy-Guided Extraction, and Grounded LLM Explanations*

**Current status**

- Manuscript and technical evaluation artifacts have been prepared.
- The previous submission was not accepted because the venue did not align with internship recommendation / information retrieval research.
- The work is being repositioned for a recommendation-system or information-retrieval venue after strengthening the evaluation methodology.

**Mandatory revisions before any resubmission**

- Replace circular synthetic-profile labels with independent relevance judgments.
- Run a genuine ablation study with saved configurations and outputs.
- Ensure all paper values match canonical evaluation reports.
- Correct model/version details and disclose evaluation limitations transparently.

---

## Slide 16 — Phase-II Outcome Assurance and Next Steps

**Phase-II assured outcome**

A working, end-to-end CareerAI recommendation platform that provides active internship retrieval, resume-based skill extraction, interpretable ranking, and validated recommendation explanations.

**Planned Phase-II completion activities**

1. Complete independent relevance annotation for a larger and more diverse set of candidate profiles.
2. Compare the full ranker against TF-IDF, skill-overlap, and embedding-only baselines using the same fixed test set.
3. Execute component-wise ablations and save scripts, inputs, configurations, and outputs.
4. Conduct error analysis for sparse resumes, vocabulary mismatch, inactive listings, and cold-start candidates.
5. Finalize a venue-appropriate research paper with reproducible methodology and transparent limitations.

---

## Slide 17 — Thank You

**Thank You**

We thank our guide, department, review panel members, faculty, and technical staff for their support and feedback.

**Project:** CareerAI — Semantic Internship Recommendation via Dense Vector Retrieval, Taxonomy-Guided Skill Extraction, and Grounded LLM Explanations

**Contact:** anaveenb7@gmail.com  
**GitHub:** https://github.com/naveenb-ai/careerai

**Questions and Suggestions**
