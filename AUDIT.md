# Codebase Audit

**Scope and method.** This is a read-only source audit performed on 2026-11-28. No application source, configuration, data, or test file was changed. Findings were derived from the current working tree, which already contains extensive uncommitted and untracked work; this report is therefore a snapshot of that tree, not a claim about the repository's last commit. File references use the current file and line numbers. “Unused” means no static reference was found in the application source; dynamic import, reflection, or external invocation can change that conclusion.

## 1. Project Structure

### Full file tree

Excluded from the tree: `.git`, `node_modules`, Python virtual environments, `dist`, `build`, coverage output, `__pycache__`, and `.pytest_cache`.

```text
ai-internship-system/
├── .claude/
│   ├── memory/MEMORY.md
│   ├── rules/orchestration.md
│   ├── settings.json
│   └── settings.local.json
├── .vscode/settings.json
├── backend/
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/001_auth_tables.py … 015_internship_freshness_lifecycle.py
│   ├── app/
│   │   ├── agents/{analyst,coach,scout,writer}_agent.py
│   │   ├── models/{agent_run,agent_state,application,builder_session,chat_log,cover_letter_draft,education,eval_case,experience,explanation_cache,interaction_event,internship,internship_skill,interview_answer,interview_question,interview_report,interview_session,linkedin_report,linkedin_session,notification,password_reset_token,project,recommendation,resume,resume_analysis,resume_data,resume_version,skill,skill_snapshot,user}.py
│   │   ├── orchestrator/{dispatcher,runner,state_manager}.py
│   │   ├── routes/{agent,applications,auth,bolt,career,drafts,interactions,internships,interview,linkedin,notifications,recommendations,resume,resume_agent,resume_analysis}.py
│   │   ├── schemas/{agent,application,builder,career,chat,draft,explanation,interaction,internship,interview,linkedin,notification,recommendation}.py
│   │   ├── scraper/
│   │   │   ├── sources/{base,freshersworld,indeed,internshala,linkedin,naukri,shine,unstop,wellfound}.py
│   │   │   └── utils/{cleaner,deduplicator,embedding_pipeline,extractor}.py
│   │   ├── services/{answer_evaluator,auth_service,behavior_service,bolt_service,builder_service,career_ai_service,career_analysis_service,career_match_service,career_path_predictor,content_optimizer,embedding_manager,embedding_service,event_logger,explanation_service,export_service,feedback_reporter,gap_analyzer,internship_freshness,interview_service,linkedin_service,llm_skill_extractor,notification_service,offline_eval,profile_scorer,question_generator,r2_storage,recommendation_engine,resume_analyzer,resume_optimizer,resume_upload_service,role_comparator,role_stack,scraper_scheduler,skill_extractor,skill_taxonomy,template_engine,test_embedding,testing,text_extractor,text_normalizer}.py
│   │   ├── utils/{dependencies,security}.py
│   │   ├── config.py
│   │   ├── database.py
│   │   └── main.py
│   ├── data/
│   │   ├── eval_reports/*
│   │   ├── evaluate_human_ground_truth.py
│   │   ├── evaluation_40_profiles_results.json
│   │   ├── golden_set.seed.json
│   │   ├── recommendation_{evaluation_candidates,ground_truth,ground_truth_schema}.json|md
│   │   └── synthetic_profiles_40.json
│   ├── scripts/{diag_signed_url,evaluate_human_ground_truth,evaluate_recommendation_baselines,evaluate_recommendation_performance,evaluate_recommendation_system,label_recommendations,measure_recommendation_latency,run_evaluation_40_profiles,run_offline_eval,seed_golden_set,verify_phase3,verify_phase4,verify_phase4_instrumentation,verify_supabase_storage_integration}.py
│   ├── templates/{corporate_classic,developer_modern,minimal_ats,student_simple,technical_professional}.html
│   ├── tests/{test_atomic_refresh,test_database_startup,test_deployment_configuration,test_health,test_phase41_interactions,test_resume_privacy,test_security_configuration,test_startup_security_order}.py
│   ├── .env and .env.example
│   ├── BACKEND_README.md, Dockerfile, Procfile, alembic.ini, railway.json
│   ├── requirements.txt and requirements_full.txt
│   ├── evaluate_recommendation_performance.py and reset_passwords.py
│   └── backup_before_freshness_migration.dump and backup_after_freshness_migration.dump
├── context/handoffs/HANDOFF-TEMPLATE.md
├── docs/
│   ├── 00_FINAL_DOCUMENTATION.md … 06_DEPLOYMENT.md
│   ├── REMEDIATION_TRACKER.md
│   └── audits/{CAREERAI_MASTER_AUDIT,backend_audit,database_audit,frontend_audit,hardcoded_and_placeholder_inventory,integration_audit,production_readiness_audit,recommendation_engine_audit,scraping_audit}.md
├── frontend/
│   ├── public/{indeed,internshala,linkedin,naukri,shine,unstop,wellfound}.png
│   ├── src/
│   │   ├── app/
│   │   │   ├── components/{BoltAI,CompanyAvatar,GlassCard,MainLayout,Sidebar,SkillGapSection,Topbar}.tsx
│   │   │   ├── components/figma/ImageWithFallback.tsx
│   │   │   ├── components/ui/{accordion,alert-dialog,alert,aspect-ratio,avatar,badge,breadcrumb,button,calendar,card,carousel,chart,checkbox,collapsible,command,context-menu,dialog,drawer,dropdown-menu,form,hover-card,input,input-otp,label,menubar,navigation-menu,pagination,popover,progress,radio-group,resizable,scroll-area,select,separator,sheet,sidebar,skeleton,slider,sonner,switch,table,tabs,textarea,toggle,toggle-group,tooltip,use-mobile,utils}.tsx|ts
│   │   │   ├── contexts/ThemeContext.tsx
│   │   │   ├── lib/{api,auth,services}.ts
│   │   │   ├── pages/{ApplicationsTracker,CareerPaths,CoverLetter,Dashboard,Internships,InterviewPrep,LinkedInAnalyzer,Login,Register,ResumeAnalyzer,ResumeBuilder,Settings,SkillGap}.tsx
│   │   │   ├── utils/linkedinParser.ts
│   │   │   ├── App.tsx and routes.ts
│   │   ├── styles/{fonts,index,tailwind,theme}.css
│   │   └── main.tsx
│   ├── .env.example and .env.production
│   ├── ACCESSIBILITY_FIXES.md, ATTRIBUTIONS.md, README.md
│   ├── guidelines/Guidelines.md
│   ├── index.html, package.json, package-lock.json, postcss.config.mjs, vite.config.ts, vercel.json
├── knowledge/{index.md,concepts/.gitkeep}
├── projects/careerai/{README.md,BACKLOG.md}
├── resume_templated/01_full_stack_react.pdf … 06_ml_project_heavy.pdf
├── test_resumes/01_full_stack_react.pdf … 06_ml_project_heavy.pdf
├── AI_SYSTEM_PLAN.md, COMPREHENSIVE_AUDIT_2026_09_13.md, MANUAL_RESUME_TEST_PLAN.md
├── ONBOARDING_ANALYSIS.md, PAPER_REVISION_SPRINT.md, PHASE_0_PLAN.md, PHASE_2_PLAN.md
├── README.md, SCORING_FIX_SUMMARY.md, career_ai_backup.sql
├── evaluate_recommendation_performance.py, requirements.txt, research.md, viva.md
└── AUDIT.md
```

### Top-level folders

| Folder | Purpose |
|---|---|
| `.claude` | Local agent configuration, rules, and session/memory material. |
| `.vscode` | Editor settings. |
| `backend` | FastAPI API, SQLAlchemy models/migrations, scraping, recommendation logic, evaluation data/scripts, and backend tests. |
| `context` | Handoff-document template. |
| `docs` | Product, deployment, testing, and prior audit documentation. |
| `frontend` | Vite/React single-page web application and static source logos. |
| `knowledge` | Placeholder knowledge-base index and concepts area. |
| `projects` | Project-level backlog and project README. |
| `resume_templated` | PDF resume fixtures/templates. |
| `test_resumes` | PDF resumes used for manual/system evaluation. |

### Significant files and modules

The backend runtime begins in `backend/app/main.py`: configuration is validated, routers are registered, development schema creation is optionally run, and scraper/model startup threads are launched. `backend/app/config.py` owns environment-backed configuration and the production/beta safety checks. `backend/app/database.py` owns the SQLAlchemy engine/session/base.

`backend/app/routes/resume.py` accepts, stores, and queues resume analysis; `backend/app/services/resume_upload_service.py` validates the declared MIME type/size and stores one file per user; `backend/app/services/r2_storage.py` implements Supabase Storage calls. `backend/app/services/resume_analyzer.py` downloads a stored resume, extracts PDF/DOCX text, parses sections/skills, persists profile data, and creates a resume embedding. `backend/app/services/skill_extractor.py` is the fixed English skill dictionary and spaCy tokenizer. `backend/app/services/text_normalizer.py` repairs some extraction artifacts.

`backend/app/routes/recommendations.py` is the cached-recommendation read/refresh/skill-gap/explanation API. `backend/app/services/recommendation_engine.py` is the core candidate selection, semantic skill matching, weighting, behavior boost, ranking, and persistence implementation. `backend/app/services/embedding_service.py` loads `all-MiniLM-L6-v2` and builds resume/job/search embeddings. `backend/app/services/role_stack.py` filters competing technology stacks. `backend/app/routes/internships.py` provides search, user-reported closure, match detail, skill-gap simulation, and explanation endpoints.

`backend/app/models/*.py` map the persistent domain entities; most material to recommendations is in `resume.py`, `resume_analysis.py`, `skill.py`, `experience.py`, `project.py`, `internship.py`, `internship_skill.py`, `recommendation.py`, `application.py`, and `interaction_event.py`. `backend/alembic/versions/*.py` evolve that PostgreSQL schema. `backend/app/scraper/` obtains/cleans job listings and creates extracted skills/embeddings; `backend/app/agents/` and `backend/app/orchestrator/` run supporting coaching/scouting/writing work. `backend/scripts/` and `backend/data/` provide offline recommendation evaluation and generated evaluation outputs.

The frontend begins at `frontend/src/main.tsx`, renders `app/App.tsx`, and declares all routes in `app/routes.ts`. `app/lib/api.ts` configures Axios/auth-token injection; `app/lib/services.ts` is the API-client layer. `pages/ResumeAnalyzer.tsx` owns upload, analysis display, career analysis, and resume optimization UI. `pages/Internships.tsx` owns recommendation display, search/filtering, refresh, save/dismiss, and explanation UI. `app/components/*` holds layout and shared visual pieces. `components/ui/*` is a large Radix/shadcn-style primitive library. `styles/*` holds Tailwind/theme/font CSS. `frontend/.env.production` selects the deployed API origin.

## 2. Dead / Unused Code

### Files/modules with no static application consumer

`backend/app/services/text_extractor.py` has no import/reference outside itself. Its `TextExtractor` duplicates the PDF/DOCX extraction implemented by the active `ResumeAnalyzer` and imports `PyPDF2` (`text_extractor.py:3`), while the checked requirements do not list `PyPDF2` (the only similarly named entry is `pypdfium2`, `backend/requirements.txt:83`). It is a dormant runtime failure if later invoked.

`frontend/src/app/components/figma/ImageWithFallback.tsx` has no static consumer. The 48-module `frontend/src/app/components/ui/` primitive library is internally cross-referenced, but no page or non-UI component imports it; it is an unused dependency island rather than part of the rendered product. This adds maintenance surface and package dependencies without current product value.

The static scan also found unused/dead declarations: `TextExtractor`, `RecommendationEngine._fetch_embedding_similarity` (`recommendation_engine.py:1330-1344`), `BehaviorProfileBuilder.STATUS_WEIGHTS` (`recommendation_engine.py:728-736`; the SQL separately hardcodes the same values at lines 759-765), `routes/recommendations.py::_get_user_skill_names` (`lines 122-125`), and `embedding_service.normalize_score` (`lines 110-127`). The model modules `models/eval_case.py` and `models/resume_data.py` have no clear static application use; their status should be confirmed against migrations/database operations before deletion because ORM metadata can be imported indirectly.

### Commented-out code

No material commented-out executable block was found in the active Python/TypeScript source. The large comment volume is explanatory/history commentary, not disabled implementation. Several obsolete “FIX” / “old implementation” comments in `recommendation_engine.py` now read as a changelog embedded in the runtime module; they are not executable dead code but make auditability harder.

### Duplicate implementations and forked logic

PDF/DOCX extraction is duplicated in `services/text_extractor.py:7-30` and `services/resume_analyzer.py:74-126`; the active path uses `pdfplumber`, while the unused path uses `PyPDF2`. This guarantees divergent behavior if both become active.

Match-label thresholds are duplicated in `services/recommendation_engine.py:516-533` and `routes/recommendations.py:45-59`. They currently agree but must be manually kept synchronized. Role detection is likewise duplicated: backend `services/role_stack.py:71-103` is richer and token-aware, while client `pages/Internships.tsx:44-60` has a separate substring-based `ROLE_KEYWORDS` mirror. The displayed badge can disagree with backend analysis when titles contain ambiguous or non-English terms.

Match explanation exists on two routes: `GET /api/internships/{id}/explain` (`routes/internships.py:555-615`), used by the frontend (`lib/services.ts:63-64`), and `POST /api/recommendations/explain/{id}` (`routes/recommendations.py:523-580`), which has no frontend consumer. Both call the same explanation service but enforce slightly different behavior when no recommendation exists.

## 3. Hardcoded Values

### Configuration/secrets/URLs

No live API key or credential was exposed by the text-pattern scan. The checked `.env.example` and documentation contain placeholders, not deployed values. The local `backend/.env` exists but was not read or reproduced because it may contain credentials; it is correctly ignored by `backend/.gitignore:5-8`. `frontend/.env.production:1` hardcodes the Railway API hostname; that is normal for a deployment environment file but creates a release-time configuration dependency. `frontend/src/app/lib/api.ts:7-10` hardcodes the local fallback `http://localhost:8000` and automatically appends `/api`.

`backend/app/config.py:56`, `61`, `80-93` contains environment-backed defaults for the frontend URL, storage bucket, provider models, and LLM timeouts. These are appropriately centralized, although the development defaults make local deployment assumptions explicit. Production protection is reasonably strong (`config.py:144-195`), rejecting known weak JWT secrets, localhost frontend URLs, disabled rate limiting, debug logging, and missing storage configuration.

### Magic thresholds and sample assumptions

The resume analyzer uses a fixed English `SKILL_KEYWORDS` set of only 35 skills (`skill_extractor.py:8-43`), a score ladder of 2/5/8/12 skills (`resume_analyzer.py:238-249`), section weights (`251-256`), action-verb score (`264-281`), and score ceiling of 92 (`284-290`). These are product policy hardcoded in runtime rather than configuration or calibration data. The action/suggestion vocabulary is explicitly India/fresher-oriented (`routes/resume_analysis.py:357-394`), including a claim about Indian internship applications; it should not be treated as universally valid behavior.

Recommendation selection/scoring is hardcoded to a 0.70 semantic skill threshold (`recommendation_engine.py:232-245`), five fixed composite weights (`232-237`), three skill weights 5/3/1 (`548-552`), behavior weighting 0.7 resume/0.3 behavior (`885-901`), a maximum behavior boost of 0.08 (`681-689`), only 50 embedding candidates (`1400-1425`), and a maximum result set of 20 (`873`, `991`). These are neither per-user nor data-calibrated and can materially alter ranking outcomes.

The frontend independently embeds categories, refresh messages, sources, role keywords, score thresholds, and date windows in `pages/Internships.tsx:15-60`, `374-406`, and `696-703`. Some thresholds mirror backend constants, but there is no shared contract; drift will silently change UI classification without a backend release.

## 4. Core Recommendation Pipeline

### Actual flow

1. **Input and upload.** The UI accepts only `.pdf,.docx` at `frontend/src/app/pages/ResumeAnalyzer.tsx:354`; it POSTs multipart data through `lib/services.ts:3-10`. The API reads the entire file into memory to determine size (`routes/resume.py:61-64`) and accepts it based only on the client-declared MIME type and a 5 MiB cap (`resume_upload_service.py:10-25`). It uploads the original file to Supabase Storage and records one `Resume` per user (`resume.py:72-81`, `resume_upload_service.py:40-69`).

2. **Parsing and analysis.** A FastAPI background task calls `ResumeAnalyzer.process_resume` (`routes/resume.py:83`). It downloads the private object (`resume_analyzer.py:24-35`, `40-71`). PDFs are parsed with `pdfplumber.extract_words`, then words are grouped solely by rounded vertical coordinate and sorted left-to-right (`86-118`). DOCX parsing takes paragraph text only (`121-126`). Normalization only repairs hyphenation/camel boundaries (`text_normalizer.py:34-57`). Parsing assumes an extractable text layer, English-like word segmentation, and a reading order represented by horizontal lines.

3. **Feature extraction/persistence.** The analyzer assumes the first nonblank extracted line is the name if it has six or fewer words (`184-191`), finds email and phone with simple regexes (`130-132`), and detects sections using substring matches for `education`, `experience`/`employment`, `project`, `skill`, and `certification` (`194-222`). It derives skills from only the recognized Skills section, otherwise the complete document (`135-140`), against the fixed English dictionary (`skill_extractor.py:8-65`). It persists skill names, raw section lines as `Experience.description` and `Project.description`, and an embedding composed **only of extracted skills** (`resume_analyzer.py:292-345`).

4. **Candidate selection and ranking.** The background refresh calls `RecommendationEngine.refresh_for_user` (`routes/resume.py:16-42`, `83-86`). The engine builds a profile from `Skill`, `Experience`, and `Project` rows (`recommendation_engine.py:1239-1277`), selects at most the 50 currently active, non-dismissed internships closest to the resume/hybrid vector (`1388-1439`), extracts required skills from `InternshipSkill` and `required_skills`, and may discard “competing stack” skills with rule lists (`1195-1235`; `role_stack.py:258-291`). Each candidate receives vector similarity, semantic skill coverage, estimated depth/domain/seniority, and a behavior boost; only weighted skill coverage is shown to users, while the composite score determines order (`255-317`, `940-993`, `1039-1167`). Result rows cache score/matched/missing skills in `recommendations`.

5. **Output.** `GET /api/recommendations` reads only cached records, filters active internships, orders by ranking score, and returns up to 20 cards (`routes/recommendations.py:176-300`). The frontend maps those records into cards at `pages/Internships.tsx:333-410`; skill gaps/explanations read the cached values rather than recomputing them.

### Real-world resume failure modes and silent quality loss

| Stage | Assumption | What breaks or degrades |
|---|---|---|
| File validation | Browser-supplied `content_type` truthfully identifies PDF/DOCX. | Renamed/spoofed uploads pass validation until a later parser fails; valid files with unusual/missing content type are rejected. No magic-byte validation exists (`resume_upload_service.py:21-25`). |
| PDF extraction | PDF contains selectable text and the nearest visual reading order is “same rounded Y, left to right.” | Scanned/image PDFs yield empty text; multi-column resumes interleave left/right columns; tables, text boxes, headers/footers, unusual fonts, ligatures, and transformed text can reorder/drop content. There is no OCR, page-quality check, or user-visible extraction warning (`resume_analyzer.py:86-118`). |
| DOCX extraction | Important content is in ordinary paragraphs. | Tables, headers, footers, text boxes, shapes, and some layout structures are ignored (`resume_analyzer.py:121-126`). |
| Identity/sections | Name is the first ≤6-word line; headers contain one of five English substrings. | Contact headings, two-column content, `Work History`, `Professional Experience`, `Technical Competencies`, localized headers, abbreviations, and non-English resumes are misclassified. Because substring matching is not header-aware, a bullet mentioning “projects” can switch the current section (`184-222`). |
| Skills | Skills appear in the selected section and match the tiny English dictionary. | Almost all tools/frameworks outside the 35 entries are silently omitted; aliases such as Node.js versus `node`, punctuation-heavy skills (C++, C#), spelling variants, domains, human-language skills, and non-English terms are unreliable (`skill_extractor.py:8-65`). |
| Embedding | Extracted skills sufficiently represent the resume. | Experience, projects, education, portfolio links, job titles, summary, and achievements do not influence the resume vector because `embed_resume` is called with skills alone (`resume_analyzer.py:323-345`; `embedding_service.py:75-84`). A good resume with missed skill extraction becomes semantically empty. |
| Experience/project depth | Raw extracted lines provide dates and technologies. | Upload analysis writes only descriptions and does not populate `Experience.start_date/end_date`, `Project.technologies`, `company`, `role`, or `name` (`resume_analyzer.py:309-319`), but ranking computes years only from dates and project relevance only from technologies (`recommendation_engine.py:1249-1277`; models at `experience.py:11-17`, `project.py:10-14`). For upload users, those ranking signals normally collapse to zero without an error. |
| Candidate pool | The top 50 embedding-nearest jobs contain all desirable jobs. | Relevant jobs outside the vector top 50 are never skill-scored or returned. If embeddings are missing/stale, selection falls back to all active jobs, changing both latency and ranking behavior (`recommendation_engine.py:1399-1429`). |
| UI completion | Analysis completes within three seconds. | The client waits exactly 3,000 ms, then declares analysis complete, fetches it, refreshes recommendations, and triggers agents (`ResumeAnalyzer.tsx:302-311`). A slow download/OCR-equivalent parse/model load leaves the UI saying “Analyzed successfully” without data and can refresh stale/empty skills. No polling/job state exists. |

The key silent failures are absence of text/skills, section misclassification, empty resume embedding, and zeroed depth signals. The pipeline commonly returns an apparently valid low-quality score rather than a processing failure; only embedding failure is logged and deliberately swallowed (`resume_analyzer.py:323-346`).

## 5. Structural / Quality Issues

The backend is feature-rich but the recommendation path is not isolated from application/UI concerns. `routes/resume_analysis.py` mixes HTTP handlers, bullet parsing, career-role inference, static suggestion content, LLM orchestration, and response construction in one large module (for example, constants and parser begin at lines 17-396; endpoints begin at 399). `recommendation_engine.py` combines candidate SQL, behavior learning, embedding cache, job analysis, skill classification, scoring, alert generation, and persistence across roughly 1,440 lines. These mixed responsibilities make calibration and regression testing difficult.

There is an API-contract inconsistency around explanations: frontend `internshipService.explainMatch` calls the `GET /internships/.../explain` route, while a separately maintained `POST /recommendations/explain/...` exists. Also, the comments in `routes/internships.py:317-324` still call `match_percentage` a composite score even though the engine writes coverage as its display percentage (`recommendation_engine.py:1056-1061`); documentation and semantics are drifting.

Critical background work has no durable job state, retry policy, or error response. `ResumeAnalyzer.process_resume` closes the DB in `finally` but lets download, parsing, persistence, or database exceptions escape (`resume_analyzer.py:24-37`); the user only sees a later missing-analysis response. The following recommendation-refresh task depends on successful analysis and has no user-visible completion/failure state. Storage `upload`, `delete`, and signed-URL requests use `requests` without timeouts (`r2_storage.py:31`, `40`, `58-66`); a network stall can exhaust request workers. Numerous broad exception handlers silently substitute fallbacks, notably semantic search (`routes/internships.py:53-109`) and frontend data load paths (`Internships.tsx:143-148`, `213`, `325-328`), hiding operational failures from the user and monitoring.

A serious integrity/control issue is that any authenticated user can mark any internship inactive globally through `POST /api/internships/{internship_id}/report-closed`; the endpoint authenticates but never checks ownership, corroboration, role, or quorum (`routes/internships.py:228-250`). One user can remove a listing for all users. The resume upload service trusts MIME metadata rather than inspecting file signatures, as noted above. JWTs are held in `localStorage` (`frontend/src/app/lib/api.ts:17-23`; `lib/auth.ts:16-18`), so an XSS issue can exfiltrate them; no CSP/security-header policy was identified in this source audit.

The root `.gitignore` intentionally ignores `career_ai_backup.sql` (`.gitignore:70-71`), but that backup exists in the workspace and is a large database export. Two additional `.dump` backups are present under `backend/`. They should be treated as sensitive operational data and kept out of routine developer distributions; the audit did not inspect their contents or assert that they are tracked.

Tests exist for health/security/startup/privacy/interactions, but no test targets the real-world parsing/layout cases requested here: scanned PDFs, tables, two columns, non-English resumes, header variants, or upload-to-recommendation completion timing. There is also no visible frontend unit/e2e test setup in `frontend/package.json` (only `dev` and `build`, lines 6-9).

## 6. UI/Frontend State

The frontend is a Vite 6 React 18 TypeScript SPA using React Router 7, Axios, Tailwind 4, Motion, Lucide, React DnD, Recharts, and a large Radix/shadcn-style component inventory (`frontend/package.json:6-90`; `routes.ts:1-43`). The actual application pages largely use custom Tailwind `GlassCard` styling and direct HTML controls, while the unused primitive subtree uses Radix/shadcn conventions. This is an inconsistent component strategy and inflates dependencies/bundle maintenance.

The visible product is functionally modern in places—authenticated routing, theme context, responsive grid classes, loading states, error banners, and optimistic save UI—but has clear inconsistency: critical role labels and filters are client-side heuristics separate from server ranking (`Internships.tsx:44-60`, `374-406`); several API errors are swallowed; and `alert()`/`window.confirm()` are still used for user flows (`Internships.tsx:228-243`, `325-328`, `876`). The recommendation page is a nearly 900-line component that contains API calls, mapping, role classification, filtering, event logging, and rendering, which makes behavioral changes risky.

No onboarding, guided tour, walkthrough, or product-tour code was found by static search across `frontend/src`. `ONBOARDING_ANALYSIS.md` is documentation/analysis, not implemented UI behavior.

## 7. Priority Ranking

| Rank | Risk to core functionality | Evidence and impact |
|---:|---|---|
| 1 | Resume parser fails silently on scanned, multi-column, table-heavy, or unusual PDFs. | `resume_analyzer.py:86-118` has no OCR, layout classifier, extraction-quality threshold, or warning. Core features can rank a user from little/no resume content while presenting normal results. |
| 2 | Fixed, English-only 35-skill extraction leaves most real skills unrepresented. | `skill_extractor.py:8-65`. Missed skills directly erase the resume embedding and displayed match coverage. |
| 3 | Uploaded resumes do not populate structured experience dates or project technologies, zeroing depth signals. | Upload persistence is description-only (`resume_analyzer.py:309-319`); ranking derives years/technologies from fields that remain null (`recommendation_engine.py:1249-1277`). This silently biases ranking for normal uploaded resumes. |
| 4 | UI assumes analysis completes in 3 seconds and can refresh on stale/empty data. | `ResumeAnalyzer.tsx:302-311`. Slow storage/model/parse behavior produces a false success state and low-quality recommendations. |
| 5 | Candidate recall is capped at the 50 closest embedding results before deterministic skill scoring. | `recommendation_engine.py:1388-1429`. Relevant roles outside that pool cannot be recommended regardless of exact skills. |
| 6 | Current scoring policy is hardcoded and largely uncalibrated. | Skill threshold/weights/boostes/caps at `recommendation_engine.py:232-245`, `548-564`, `681-689`, `873`, and `1408`; ATS score ladder at `resume_analyzer.py:238-290`. Changes to job mix or user population can degrade rankings without errors. |
| 7 | Resume-processing failure is not durable or user-visible. | `resume_analyzer.py:24-37` and `323-346`; `routes/resume.py:83-86`. Users can be left with a stored file but no analysis/recommendations and no actionable state. |
| 8 | Any logged-in user can globally deactivate any listing. | `routes/internships.py:228-250`. This can remove otherwise valid recommendations for every user and enables trivial data poisoning. |
| 9 | Redundant/forked extraction, labeling, role detection, and explanation routes can drift. | `text_extractor.py:7-30` vs. `resume_analyzer.py:74-126`; labels at `recommendation_engine.py:516-533` and `routes/recommendations.py:45-59`; frontend/backend role rules; dual explain routes. |
| 10 | UI and code organization mask errors and impede safe iteration. | Swallowed frontend requests (`Internships.tsx:143-148`, `213`, `325-328`), unbounded storage calls (`r2_storage.py:31,40,58-66`), giant mixed-concern modules, and an unused 48-file UI primitive island. This is lower immediate ranking risk but raises the probability that ranking defects escape notice. |

