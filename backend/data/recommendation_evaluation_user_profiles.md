# CareerAI — Recommendation Evaluation User Profiles

Generated: 2026-09-21T07:52:00Z  
Purpose: Reference for human relevance labeling of `recommendation_evaluation_candidates.json`

**Data sources (read-only, no production data modified):**

| Table | Fields used |
|-------|-------------|
| `users` | id, name, email, created_at |
| `resumes` | id, file_name, file_url, file_size, file_type, uploaded_at, embedding IS NOT NULL |
| `skills` | user_id, skill_name, category |
| `experiences` | user_id, company, role, description, start_date, end_date |
| `projects` | user_id, name, description, technologies |
| `educations` | user_id, institution, degree, field, start_year, end_year |
| `resume_data` | user_id, email, phone, summary (checked — no rows for any of these 6 users) |

Resume file content (PDF/DOCX) is stored in Supabase Storage and was NOT
fetched. Only the metadata and structured profile fields extracted into the
database are available here.

---

## USER 1

- **Resume ID:** a4e3b676-505f-4ac8-8c56-bd5d3f4d2bd1
- **Resume filename:** My_Resume.pdf
- **Resume file URL:** https://knwwvuwfxrutjelktpbd.supabase.co/storage/v1/object/public/resumes/1/585c037d-3d9e-430c-a880-4f3a7534094c_My_Resume.pdf
- **File size:** 290,678 bytes (~284 KB)
- **File type:** PDF
- **Uploaded:** 2026-03-09
- **Embedding:** YES
- **Skills:** *(none recorded in `skills` table)*
- **Experiences:** *(none recorded)*
- **Projects:** *(none recorded)*
- **Education:** *(none recorded)*
- **Resume text extracted (resume_data):** No row — not available
- **Account name:** Test User (test@example.com) — created 2026-03-09

**Profile summary for labeling:**  
No structured profile data exists in the database beyond the resume file
itself. The resume embedding was generated from the raw PDF, but the
extracted text was not stored. Skills, experience, education, and projects
tables are all empty for this user. The user appears to be a test/demo
account ("Test User", "test@example.com").

**Labeling guidance:** The original PDF is accessible at the Supabase URL
above if you wish to open it to judge relevance. Without it, you cannot
reliably judge whether any specific internship is relevant. Consider
**skipping this user** (`s` for all items) unless you download and read
the actual resume PDF.

---

## USER 2

- **Resume ID:** d59d2920-11fe-4be2-9b5c-cfd7034f760a
- **Resume filename:** Resume1_Backend_dev.docx
- **Resume file URL:** https://rlbkraahgpkcrrgsupeu.supabase.co/storage/v1/object/public/resumes/2/9cd91405-4f2d-4320-9ccf-c77dd5166cd5_Resume1_Backend_dev.docx
- **File size:** 18,056 bytes (~18 KB)
- **File type:** DOCX
- **Uploaded:** 2026-03-10
- **Embedding:** YES
- **Skills (from `skills` table):**
  aws, azure, django, docker, fastapi, gcp, go, java, kubernetes,
  mongodb, postgresql, python, redis, rust, sql
- **Experiences:** *(none recorded)*
- **Projects:** *(none recorded)*
- **Education:** *(none recorded)*
- **Resume text extracted (resume_data):** No row — not available
- **Account name:** John Peter (unclejohnn34@gmail.com) — created 2026-03-09

**Profile summary for labeling:**  
Strong backend engineering profile. Skills span Python web frameworks
(Django, FastAPI), cloud platforms (AWS, Azure, GCP), containerisation
(Docker, Kubernetes), databases (PostgreSQL, MongoDB, Redis), and systems
languages (Go, Rust, Java). The filename "Resume1_Backend_dev.docx"
confirms the backend focus. No experience, project, or education records
are stored in the database — the DOCX file itself is the primary source.

**Labeling guidance:** This user is the strongest candidate for a
controlled evaluation. You can confidently judge internship relevance from
the 15 recorded skills alone:
- Backend/cloud/DevOps internships requiring Python, FastAPI, Django,
  Docker, Kubernetes, AWS/Azure/GCP, PostgreSQL, Redis → **likely relevant**
- Pure frontend, mobile, data-science/ML, marketing, design → **likely not relevant**

---

## USER 3

- **Resume ID:** cabd66a8-6b14-4347-9ab6-65208cf31316
- **Resume filename:** Resume5_Cyber.docx
- **Resume file URL:** https://rlbkraahgpkcrrgsupeu.supabase.co/storage/v1/object/public/resumes/3/0cb9b481-2f51-4bbb-a3e9-8024a90f7671_Resume5_Cyber.docx
- **File size:** 18,357 bytes (~18 KB)
- **File type:** DOCX
- **Uploaded:** 2026-03-21
- **Embedding:** YES
- **Skills (from `skills` table):** python
- **Experiences:** *(none recorded)*
- **Projects:** *(none recorded)*
- **Education:** *(none recorded)*
- **Resume text extracted (resume_data):** No row — not available
- **Account name:** AnadeArmas (anadearmasofficial69@gmail.com) — created 2026-03-21

**Profile summary for labeling:**  
Only one skill recorded: Python. The filename "Resume5_Cyber.docx"
strongly implies a **cybersecurity** background, but this is inferred from
the filename only — not from structured data. The actual resume content is
in the DOCX file at the Supabase URL. The resume embedding was generated
from that content and drives the recommendations, but the text was not
stored in the database.

**Labeling guidance:** With only one confirmed skill and a probable
cybersecurity focus (from filename), judgment is limited without the
actual DOCX. The embedding will have directed recommendations toward
cybersecurity/backend/Python roles. Consider opening the DOCX before
labeling. If you cannot access it, you can still make a reasonable judgment
for internships requiring Python + security skills vs. entirely unrelated
domains.

---

## USER 4

- **Resume ID:** aec7cd1d-4b20-429a-b956-94626406124f
- **Resume filename:** myresume.pdf
- **Resume file URL:** https://rlbkraahgpkcrrgsupeu.supabase.co/storage/v1/object/public/resumes/4/0d322402-faa7-4d0f-bfee-aa9f5a5dd073_myresume.pdf
- **File size:** 110,057 bytes (~107 KB)
- **File type:** PDF
- **Uploaded:** 2026-06-21
- **Embedding:** YES
- **Skills (from `skills` table):**
  docker, fastapi, git, javascript, nlp, postgresql, python, pytorch,
  scikit-learn, sql
- **Experiences:** *(none recorded)*
- **Projects:** *(none recorded)*
- **Education:** *(none recorded)*
- **Resume text extracted (resume_data):** No row — not available
- **Account name:** Testing (test123@gmail.com) — created 2026-06-21

**Profile summary for labeling:**  
Mixed backend + ML/AI profile. Python ecosystem is strong (FastAPI,
PyTorch, scikit-learn, NLP). Also covers databases (PostgreSQL, SQL),
infrastructure basics (Docker, Git), and JavaScript. The combination of
FastAPI + PyTorch + NLP + scikit-learn points to an ML engineering or
applied AI intern profile. Account name is "Testing" — this may be a
test account rather than a real user.

**Labeling guidance:** Good candidate for labeling despite the test-account
name, because 10 specific technical skills are recorded. Likely relevant:
- ML/AI/NLP internships (PyTorch, scikit-learn, NLP) → relevant
- Backend Python internships (FastAPI, PostgreSQL, Docker) → relevant
- Full-stack internships with Python/JS → borderline relevant
- Pure DevOps, mobile, design, marketing → not relevant

---

## USER 5

- **Resume ID:** 494fe8fa-9acf-466b-8db2-9268152c7fc8
- **Resume filename:** final_resume.pdf
- **Resume file URL:** https://rlbkraahgpkcrrgsupeu.supabase.co/storage/v1/object/public/resumes/5/8d32fdb3-a1e3-4faa-96be-0e5b456c2a7b_final_resume.pdf
- **File size:** 102,703 bytes (~100 KB)
- **File type:** PDF
- **Uploaded:** 2026-07-09
- **Embedding:** YES
- **Skills (from `skills` table):**
  docker, fastapi, git, javascript, nlp, postgresql, python, pytorch,
  scikit-learn, sql
- **Experiences:** *(none recorded)*
- **Projects:** *(none recorded)*
- **Education:** *(none recorded)*
- **Resume text extracted (resume_data):** No row — not available
- **Account name:** Dass (unclejohn360@gmail.com) — created 2026-07-09

**Profile summary for labeling:**  
Identical skill set to user 4 (docker, fastapi, git, javascript, nlp,
postgresql, python, pytorch, scikit-learn, sql). The PDF filename is
"final_resume.pdf" and the account was created later (July 2026 vs June
2026 for user 4). This may be a second test account with the same skill
set, or a different person who uploaded a similarly-scoped resume.

**Labeling guidance:** Same guidance as user 4. Because the skill profile
is identical to user 4, the labeling decisions for this user will likely
be identical. You may choose to label only one of the two and apply the
same judgments to the other — but note this in the paper as a limitation
(two users with identical recorded skills reduce the effective sample size).

---

## USER 9

- **Resume ID:** 744f7ba4-8f46-4fa4-a8d8-902aba35bdca
- **Resume filename:** test_resume.pdf
- **Resume file URL:** https://example.com/test_resume.pdf  *(placeholder URL — file does not exist at this address)*
- **File size:** 1,000 bytes (~1 KB — abnormally small; likely a placeholder)
- **File type:** PDF
- **Uploaded:** 2026-08-15
- **Embedding:** YES
- **Skills:** *(none recorded)*
- **Experiences:** *(none recorded)*
- **Projects:** *(none recorded)*
- **Education:** *(none recorded)*
- **Resume text extracted (resume_data):** No row — not available
- **Account name:** Test Rec User (testrec@example.com) — created 2026-08-15

**Profile summary for labeling:**  
This is clearly a synthetic test account. The file URL is
`https://example.com/test_resume.pdf` (a placeholder domain), the file
size is 1,000 bytes (far too small for a real resume), the name is
"Test Rec User", and the email is "testrec@example.com". Despite this, a
resume embedding was generated — meaning the system embedded some content,
but that content was almost certainly test/placeholder text.

**Labeling guidance:** **Skip all recommendations for this user** (`s` for
every item). Relevance judgments based on a synthetic test resume cannot
be used as valid ground truth. Including this user's labels would
contaminate the evaluation dataset.

---

## Summary table

| user_id | Name | Resume file | Skills recorded | Labeling recommendation |
|---------|------|-------------|-----------------|------------------------|
| 1 | Test User | My_Resume.pdf (284 KB PDF) | 0 | Open PDF before labeling; otherwise skip |
| 2 | John Peter | Resume1_Backend_dev.docx (18 KB) | 15 (backend/cloud) | **Label** — strong profile, clear domain |
| 3 | AnadeArmas | Resume5_Cyber.docx (18 KB) | 1 (python) | Open DOCX before labeling; borderline |
| 4 | Testing | myresume.pdf (107 KB PDF) | 10 (backend/ML) | **Label** — test account but real skills |
| 5 | Dass | final_resume.pdf (100 KB PDF) | 10 (identical to user 4) | **Label** — note identical skills to user 4 |
| 9 | Test Rec User | test_resume.pdf (1 KB, placeholder) | 0 | **Skip all** — synthetic test account |

**Effective sample for controlled evaluation:** 3–4 users (2, 4, 5 are the
clearest candidates; 3 requires opening the DOCX first; 1 requires opening
the PDF; 9 should be excluded entirely).

---

## Accessing the resume files

All PDFs/DOCXs are stored in Supabase Storage. To open them:

1. Copy the `file_url` for the user you want.
2. Paste it into a browser — Supabase public buckets serve the file directly.
3. User 9's URL (`https://example.com/test_resume.pdf`) is a placeholder and
   will not resolve.

The resume files are the only source of the full resume text. The database
does not store extracted resume text for any of these 6 users.
