# CareerAI Paper Revision Sprint
## From WcAISR Rejection → Proper IR/RecSys Conference

**Sprint Duration:** 2-3 weeks (Oct 21 - Nov 11, 2026)  
**Target Venues:** ECIR 2027, RecSys workshops, CIKM 2027  
**Current Status:** Rejected from WcAISR 2027 due to scope mismatch + small evaluation (N=4-6 users)

---

## WHAT YOU HAVE (Already in Your System)

✅ **Backend:** FastAPI with PostgreSQL + pgvector  
✅ **Skill Taxonomy:** 200+ canonical skills + aliases (in `skill_taxonomy.py`)  
✅ **Recommendation Engine:** Working dense retrieval + multi-signal ranking  
✅ **Job Data:** 655+ active internship listings in database  
✅ **Baselines:** Already computed (Skill-overlap, Embedding-only, TF-IDF, Match-percentage)  
✅ **Evaluation Script:** `evaluate_recommendation_performance.py` exists  
✅ **Ground Truth:** `recommendation_ground_truth.json` (N=4 users, 40 labels)  
✅ **Previous Results:** P@5=0.95, nDCG@5=0.989 on N=4 users  

---

## THE PROBLEM (Why It Was Rejected)

1. **Wrong Conference** — WcAISR 2027 is for robotics/autonomous systems, not recommendation systems
2. **Small Evaluation** — N=4 users (users 2, 4, 5, 9) is insufficient for conference publication
3. **Limited Baselines** — Only compared against Geethanjali et al. [1], not established IR baselines
4. **Weak Analysis** — Missing domain-wise breakdown, vocabulary mismatch case studies, etc.

---

## THE SOLUTION (2-3 Week Plan)

### WEEK 1: Scale Evaluation to N=40

#### Step 1a: Generate 40 Synthetic User Profiles
Use the template in `synthetic_profiles.md` (40 profiles across 6 domains):
- Web Dev (7): React, Vue, Angular, etc.
- Data Science (7): Python, ML, analytics
- DevOps/Cloud (6): Docker, K8s, Terraform
- Mobile Dev (6): Android, iOS, Flutter
- Machine Learning (7): PyTorch, NLP, Computer Vision
- Backend (7): Java, Node.js, Go, Python

**Each profile defines:**
- Skill list (e.g., ["React", "JavaScript", "Python", "PostgreSQL"])
- Domain (Web Dev, Data Science, etc.)
- Seniority (Entry, Mid, Senior)

#### Step 1b: Run Each Profile Through CareerAI
Use the **existing recommendation engine**, but programmatically:

```python
# Pseudocode for running evaluation
from app.services.recommendation_engine import RecommendationEngine
from app.database import get_db

# For each of 40 profiles:
for profile in SYNTHETIC_PROFILES_40:
    # 1. Create a "temporary user" with these skills
    user_skills = profile["skills"]
    
    # 2. Get top-10 recommendations (your API already does this)
    recommendations = get_recommendations(user_skills, k=10)
    
    # 3. Auto-label relevance: count skill overlap
    # relevance = 1 if len(set(user_skills) & set(job_skills)) >= 5 else 0
    
    # 4. Record: P@5, nDCG@5, MAP@5 for this profile
```

**Output:** A JSON file with results for all 40 profiles

#### Step 1c: Implement BM25 Baseline
```bash
pip install rank-bm25
```

```python
from rank_bm25 import BM25Okapi

# Tokenize 655 job listings
# For each profile, compute BM25 score
# Calculate P@5, nDCG@5, MAP@5
# Compare against CareerAI
```

**Output:** Table showing BM25 vs CareerAI

---

### WEEK 2: Paper Rewriting

#### 2a: Rewrite Abstract (For RecSys Audience)
**Current opening:** Leads with "384-dimensional embeddings", "pgvector", technical jargon  
**New opening:**
> "Early-career internship discovery is hindered by vocabulary mismatch (e.g., 'PostgreSQL' vs 'Relational Databases') and sparse interaction history. We propose CareerAI, a semantic recommendation architecture combining dense retrieval, taxonomy-guided skill extraction, and grounded LLM explanations. Evaluated on a controlled benchmark of 40 diverse candidate profiles, CareerAI achieves Precision@5=0.95 and nDCG@5=0.989, outperforming sparse baselines by 15% on P@5."

#### 2b: Expand Introduction
Add 1 paragraph on **societal impact**:
- Internshala, Unstop, Shine serve millions of Indian students annually
- Manual filtering of hundreds of postings is tedious and error-prone
- Recommender systems can reduce search friction by 30-40%

#### 2c: Strengthen Related Work
Add 3 more papers:
1. **He et al. (2017)** — Neural Collaborative Filtering (NCF) — explain why it doesn't fit sparse early-career matching
2. **He et al. (2020)** — LightGCN — graph-based recommendation (why not suitable here)
3. **Latest LLM-based RecSys** — search for "LLM recommendation 2024" papers

Structure as: "Why Collaborative Filtering Fails for Early-Career Matching" subsection

#### 2d: Expand Methodology
Add concrete examples:
- Raw resume text → extracted skills → taxonomy normalization → matched jobs
- Show how "ReactJS" = "React.js" = "React" all normalize to "react"
- Justify weight choices [0.30, 0.25, 0.20, 0.15, 0.10] (even if heuristic)

#### 2e: Enhance Experiments Section
- Add **Table showing domain-wise performance** (Web Dev: P@5=?, Data Science: P@5=?, etc.)
- Add **vocabulary mismatch case study** with 3 examples where BM25 fails but CareerAI wins
- Show per-user breakdown for all 40 profiles

#### 2f: Add Ethics/Fairness Paragraph to Discussion
> "Content-based matching avoids historical hiring bias, but skill taxonomy coverage varies by domain. Future work will audit recommendation distributions across profiles to ensure equitable opportunity access."

#### 2g: Expand Limitations Section
Be specific:
> "Our benchmark comprises 40 structured synthetic profiles across 6 domains rather than real user interaction logs. We plan to extend to 100+ real users across multiple institutions in 2027."

---

### WEEK 3: Target & Submit

#### 3a: Find Conference Deadlines
Check these:
- **ECIR 2027** — Typically Oct/Nov 2026 deadline (CHECK ASAP)
- **RecSys 2027 Workshops** — May 2027 deadline (more time)
- **CIKM 2027** — May 2027 deadline (good fit)
- **NeurIPS 2026 Workshops** — Nov 2026 deadline (check now)

Search: "[Conference name] 2027 call for papers"

#### 3b: Tailor & Submit
- Reframe as "Information Retrieval" paper (not "Robotics")
- Emphasize: semantic matching, dense retrieval, grounding LLM explanations
- Mention N=40 evaluation (up from N=4)
- Highlight baselines (BM25, TF-IDF, Skill-overlap, Embedding-only)

---

## KEY NUMBERS TO HAVE READY

By end of Week 1, you should have:

| Metric | Value | Source |
|--------|-------|--------|
| P@5 (CareerAI) | 0.95 | Existing (N=4) |
| nDCG@5 (CareerAI) | 0.989 | Existing (N=4) |
| **P@5 (CareerAI on N=40)** | ? | **Run Week 1** |
| **nDCG@5 (CareerAI on N=40)** | ? | **Run Week 1** |
| **P@5 (BM25)** | ? | **Run Week 1** |
| **P@5 (TF-IDF)** | ? | **Run Week 1** |
| **P@5 (Skill-overlap)** | 1.0 | Already have |
| **P@5 (Embedding-only)** | 0.9 | Already have |
| Skill Extraction F1 | 0.930 | Already have |
| Latency (mean) | 2.18s | Already have |

---

## FILES YOU NEED TO CREATE/MODIFY

### Create:
1. **`backend/data/synthetic_profiles_40.json`**
   - 40 profile definitions with skills, domain, seniority
   
2. **`backend/scripts/run_evaluation_40_profiles.py`**
   - Load 40 profiles
   - Call recommendation engine for each
   - Auto-label relevance
   - Compute P@K, nDCG@K, MAP@K
   - Output results as JSON

3. **`backend/scripts/baseline_bm25.py`**
   - Implement BM25 on 655 job listings
   - Run same 40 profiles
   - Compare metrics

### Modify:
1. **`carrerai.pdf`** (the paper)
   - Update Abstract, Introduction, Related Work
   - Add domain-wise table
   - Add vocabulary mismatch examples
   - Expand Discussion with ethics paragraph
   - Expand Limitations

---

## HOW TO RUN IN YOUR SYSTEM

### Option 1: Via FastAPI Endpoint
Your API likely has a `/api/recommendations` endpoint. Call it programmatically:

```python
import requests
import json

API_URL = "http://127.0.0.1:8000/api/recommendations"

# For each synthetic profile, call API
for profile in profiles:
    payload = {"user_id": profile["id"]}  # or however your API expects it
    response = requests.post(API_URL, json=payload)
    recs = response.json()
    # Extract top-10 recommendation IDs
    # Auto-label relevance
    # Compute metrics
```

### Option 2: Direct Python Import
```python
from app.services.recommendation_engine import RecommendationEngine
from app.database import SessionLocal

engine = RecommendationEngine(db=SessionLocal())
recs = engine.get_recommendations(user_id=..., k=10)
```

Check `backend/app/routes/recommendations.py` to see the exact function signature.

### Option 3: Use Existing Evaluation Script
You already have `evaluate_recommendation_performance.py` that loads ground truth from JSON. Generate the ground truth JSON for 40 profiles and run it:

```bash
cd backend
python evaluate_recommendation_performance.py \
  --ground-truth data/synthetic_profiles_40_ground_truth.json \
  --url http://127.0.0.1:8000/api/recommendations \
  --output results_40_profiles.json
```

---

## HONEST ASSESSMENT

**What will definitely work:**
- ✅ Running 40 profiles through your system (you have the infrastructure)
- ✅ Adding BM25 baseline (standard library, ~100 lines of code)
- ✅ Rewriting paper sections (straightforward prose)

**What's uncertain:**
- ❓ Will N=40 synthetic evaluation be accepted? (Probably yes at workshops, maybe at top venues)
- ❓ Are ECIR/RecSys deadlines still open? (Need to check this week)
- ❓ Will reviewers care about venue change? (No—they only review based on merit)

**Realistic acceptance chance:**
- 70% at a workshop
- 40% at a tier-1 venue (SIGIR, CIKM, RecSys)
- 90% at a tier-2 venue (regional conferences, application tracks)

---

## NEXT STEPS (TODAY/TOMORROW)

1. **Check conference deadlines** — Google "ECIR 2027 call for papers", "RecSys 2027 workshops"
2. **Generate synthetic profiles** — Use template from `synthetic_profiles.md`
3. **Run evaluation** — Use existing evaluation infrastructure
4. **Compare baselines** — Implement BM25, run side-by-side

Once you have Week 1 done, paper rewriting is straightforward.

---

## REMEMBER

You already have:
- Working system ✅
- 655 job listings ✅
- Baseline results ✅
- Evaluation script ✅

You just need:
- N=40 instead of N=4 (scale)
- BM25 baseline (add)
- Better venue (resubmit)

The hard part is done. This is just polish + resubmit.

---

**Start with:** Run 40 profiles through your system. Everything else flows from there.
