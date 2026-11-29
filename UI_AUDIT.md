# UI Audit — CareerAI Frontend

**Date:** 2026-11-29  
**Auditor:** Read-only Playwright audit (headless Chromium 1440×900)  
**Account:** unclejohnn34@gmail.com (user_id: 2, name: John Peter)  
**Frontend:** http://localhost:5173  
**Backend:** http://localhost:8000  
**Method:** Automated DOM capture + console/network interception + source code review. No code was modified.

---

## 1. Login (`/login`)

**Status: Working**

- Login form renders correctly. Email + password fields found and filled; `button[type="submit"]` submits.
- POST `/api/auth/login` succeeds; `token` and `user` written to `localStorage`. Redirect to `/` happens correctly.
- No console errors during login flow.

---

## 2. Dashboard (`/`)

**Status: Partially broken — CORS failure hides all application data**

### 2.1 CORS error on `GET /api/applications`

```
Access to XMLHttpRequest at 'http://localhost:8000/api/applications'
from origin 'http://localhost:5173' has been blocked by CORS policy:
No 'Access-Control-Allow-Origin' header is present on the requested resource.
```

Fires **twice** per page load (the component mounts, then remounts via StrictMode). The backend `get_allowed_origins()` in [`backend/app/config.py:135`](../backend/app/config.py) returns `["http://localhost:5173", "http://localhost:3000"]` only when `ENVIRONMENT` is not `beta`/`production`. If the running process has `ENVIRONMENT=beta` or `production` set (or if `FRONTEND_URL` in `.env` does not exactly match `http://localhost:5173`), the CORS header is omitted for this origin and every `/api/applications` call fails.

**Visible consequence:** All four stat cards show 0, the Application Trends chart says "Application data is unavailable right now.", the Application Status pie chart is empty, and Recent Activity shows "No recent activity yet." — even though the user may have applications. This is the most user-visible failure on the dashboard.

Source: [`frontend/src/app/pages/Dashboard.tsx:62`](../frontend/src/app/pages/Dashboard.tsx) calls `applicationService.getAll()` → catches the CORS error at line 108 → sets `applicationError = true`.

### 2.2 `POST /api/resume/career-analysis` returns `_error: true`

The career-analysis endpoint responds 200 but with:
```json
{
  "target_role": "Software Engineer",
  "confidence": 0,
  "reasoning": "Unable to analyse resume at this time.",
  "match_score": 0,
  "_error": true,
  "present_skills": []
}
```

Dashboard catches this and shows "Not enough data yet. Analyze a resume to see your skills." in the Resume Skills card — even though the user has an analysed resume with 15 skills visible on the Resume Analyzer page. The dashboard pulls skills from `career-analysis.present_skills`, not from the resume analysis endpoint, so a backend failure in the LLM/AI path silently empties the skills widget.

Source: [`frontend/src/app/pages/Dashboard.tsx:116–122`](../frontend/src/app/pages/Dashboard.tsx).

### 2.3 Stat card `change` field always empty

All four stat cards render "from last month" with no delta value — the `change` field in the stats array is always `''` and no calculation populates it. The green "from last month" label misleads users into thinking there is positive momentum.

Source: [`frontend/src/app/pages/Dashboard.tsx:85–90`](../frontend/src/app/pages/Dashboard.tsx) — `change` is never computed.

### 2.4 Double API calls on every page load

Every route fires each API request twice. React 18 StrictMode double-invokes effects in development. All `useEffect` data-fetching functions run twice, meaning every page load makes duplicate hits to `/api/notifications`, `/api/auth/me`, and each page-specific endpoint. Not a bug in production builds, but it inflates network traffic in dev and can mask race conditions.

---

## 3. Resume Analyzer (`/resume-analyzer`)

**Status: Functional — minor issues**

- File upload, score display (82/100), skills list (15 skills), ATS badge, and "Analyse My Career Profile" / "BULLET REWRITER" / "Improve Resume with AI" buttons all render.
- `GET /api/resumes/me` and `GET /api/resume/{id}/analysis` both return 200 with valid data.
- No console errors on this route.

### 3.1 No error state if resume upload fails mid-flight

The upload button has no visible error boundary — a network error during upload would be swallowed silently (not observed, inferred from code review; `resumeService.upload` has no `.catch` shown in the page component).

### 3.2 "BULLET REWRITER" label is all-caps in the UI

Minor: the button text "BULLET REWRITER" is visually inconsistent with the sentence-case style used everywhere else ("Analyse My Career Profile", "Improve Resume with AI").

---

## 4. Internships (`/internships`)

**Status: Mostly working — CORS error on saved-applications check**

### 4.1 CORS error on `GET /api/applications?status=saved`

Same root cause as §2.1. Fires twice per load. The Internships page calls `applicationService.getAll('saved')` to check which internships are already saved (to disable the Save button on those cards).

**Visible consequence:** Every internship card's "Save" button is active regardless of whether the user already saved it. If the user tries to save an already-tracked internship, the backend returns HTTP 400 "Already tracking this internship" and the error surfaces as a toast/alert. The UX is degraded but not fully broken.

Source: search for `getAll('saved')` call in [`frontend/src/app/pages/Internships.tsx`].

### 4.2 `new_this_week` stat shows 0

`GET /api/internships/stats` returns `{"total_positions": 750, "new_this_week": 0, "high_match": 13, "saved": 2}`. The `new_this_week: 0` value is real data (no new scrapes this week), but it looks broken to users. This is a data/backend freshness issue, not a frontend bug.

### 4.3 Internship company field sometimes shows "Company"

Several listings in the page text show `company: "Company"` — a literal string, not a real company name. These come from the backend data, not frontend rendering. Example: "Python Developer - Generative AI — Company". The frontend renders whatever `internship.company` is; the gap is in the scraper/ingestion pipeline.

---

## 5. Career Paths (`/career-paths`)

**Status: Working — data quality issues**

- `GET /api/career/paths` returns 200 with 5 career path objects; paths render correctly.
- No console errors.

### 5.1 All paths show identical `salary_range`, `growth_rate`, and `open_positions`

Every career path object returns:
```json
"salary_range": "₹6-20 LPA",
"growth_rate": "+18%",
"open_positions": 12000
```

This is the same value for Data Scientist, Backend Developer, ML Engineer, Full Stack Developer, and DevOps/Cloud Engineer. The data is clearly hardcoded or defaulted in the backend rather than being path-specific. These fields are displayed prominently in the UI on each path card.

Source: `GET /api/career/paths` response body; frontend renders `path.salary_range`, `path.growth_rate`, `path.open_positions` from [`frontend/src/app/pages/CareerPaths.tsx`].

### 5.2 "View Roadmap" button destination unknown

The page has "View Roadmap" buttons per path, but the page text does not confirm they navigate anywhere meaningful. Source code review needed to confirm if the route exists; `/skill-gap/:id` exists in [`frontend/src/app/routes.ts:33`](../frontend/src/app/routes.ts) but it takes an internship `id`, not a career path `path_id`.

---

## 6. Applications (`/applications`)

**Status: Broken on load — CORS error prevents all data from appearing**

### 6.1 `GET /api/applications` blocked by CORS (same as §2.1)

`applicationService.getAll()` throws on mount. The page catches the error and sets `apps = []`. The board shows the full empty-state ("No applications yet. Start tracking internships from your AI-matched recommendations.") even if the user has tracked applications. The Kanban board never renders.

Source: [`frontend/src/app/pages/ApplicationsTracker.tsx:510–527`](../frontend/src/app/pages/ApplicationsTracker.tsx).

### 6.2 No error message shown to user on load failure

When `applicationService.getAll()` fails, the catch block sets `apps = []` and `setLoading(false)` silently. The user sees an empty board with no indication that a network error occurred — they may think they have no applications.

Source: [`frontend/src/app/pages/ApplicationsTracker.tsx:524–526`](../frontend/src/app/pages/ApplicationsTracker.tsx).

---

## 7. Interview Prep (`/interview-prep`)

**Status: Functional — UI display gaps in stats**

### 7.1 "Best Score" stat card shows `—` (em dash)

`GET /api/interview/history` returns 11 sessions, all with `overall_score: null` and `status: "in_progress"`. Since no session has a completed score, `bestScore = 0` and `stats.time` is set to `'—'` (the em dash fallback). The card label is "Best Score" but the value `—` is not explained to the user.

Source: [`frontend/src/app/pages/InterviewPrep.tsx:63–67`](../frontend/src/app/pages/InterviewPrep.tsx).

### 7.2 Category cards show `—` for question counts

The question count under each category card (`Technical — questions`, `Behavioral — questions`, etc.) shows `—` because `questions` state starts empty and is only populated after a session is started. On initial page load with no active session, the count fallback is `'—'`.

Source: [`frontend/src/app/pages/InterviewPrep.tsx:204`](../frontend/src/app/pages/InterviewPrep.tsx).

### 7.3 11 past sessions all stuck in `in_progress`

All 11 historical sessions show `overall_score: null` / `status: "in_progress"`. No session has ever been marked complete. Either the complete-flow has never been used or `POST /api/interview/complete` has not been called correctly. The UI correctly labels them "In Progress" but the volume suggests a data quality issue — sessions that were abandoned mid-flow were never cleaned up.

### 7.4 Emoji/special characters render as `?` or `□` boxes

In the feedback area and category cards, the source code uses literal emoji characters (e.g. `✅`, `🏆`, `🎯`, `⚡`) that render as replacement characters in the page text. This is a font/encoding issue in the headless browser capture, so the actual browser may render them correctly. Flag for manual verification.

Source: [`frontend/src/app/pages/InterviewPrep.tsx:271`](../frontend/src/app/pages/InterviewPrep.tsx) — `⏱ {q.time}`, `✅ Strengths`, etc.

### 7.5 "AI Interview Coach" card is permanently `?? Coming Soon`

The card at the bottom of the page has a hardcoded `?? Coming Soon` badge. The `??` prefix is a broken emoji (likely 🎙️ lost in encoding). Minor, but visible.

Source: [`frontend/src/app/pages/InterviewPrep.tsx:449`](../frontend/src/app/pages/InterviewPrep.tsx).

---

## 8. Cover Letter (`/cover-letter`)

**Status: Functional**

- `GET /api/internships?limit=50` returns 200; internship dropdown populates correctly with 50+ entries.
- `GET /api/drafts` returns 200.
- No console errors.
- Generate flow not tested (read-only pass).

---

## 9. LinkedIn Analyzer (`/linkedin-analyzer`)

**Status: Functional — input-only, no previous analysis to display**

- Page renders the 3-step paste instructions and "Analyze Profile" button.
- No API calls on load beyond auth/notifications.
- No console errors.
- `GET /api/linkedin/latest` is not called on mount — if the user has a prior analysis, it is not surfaced on load.

Source: [`frontend/src/app/lib/services.ts:222`](../frontend/src/app/lib/services.ts) — `linkedinService.getLatest()` exists but is not called by the page on mount.

---

## 10. Resume Builder (`/resume-builder`)

**Status: Functional — template selection is cosmetic only**

- Page renders with section checklist (all "pending"), template picker, and AI Assistant panel.
- Three of the four templates ("Professional", "Creative", "Minimal") are marked `soon` and are disabled.
- No API calls on load beyond auth/notifications.
- No console errors.
- Preview pane shows "Your Name / Your Title / your@email.com" — these are placeholder values in the template, not the user's data. This is intentional (the builder fills them in), but could confuse a first-time user who lands on the page.

Source: [`frontend/src/app/pages/ResumeBuilder.tsx`].

---

## 11. Settings (`/settings`)

**Status: Broken — page crashes with React error boundary**

### 11.1 `useTheme must be used within a ThemeProvider` — page renders error boundary

```
Error: useTheme must be used within a ThemeProvider
    at useTheme (ThemeContext.tsx:85:11)
    at Settings (Settings.tsx:31:31)
```

The Settings page calls `useTheme()` at line 23 of [`frontend/src/app/pages/Settings.tsx`](../frontend/src/app/pages/Settings.tsx). `ThemeProvider` wraps the entire app in [`frontend/src/app/App.tsx:7`](../frontend/src/app/App.tsx), so `Settings` *is* inside the provider — but the error fires consistently in the headless audit.

The likely cause: React Router's `ErrorBoundary` catches the error before `ThemeProvider` can mount, or `ThemeProvider` has a conditional render path. Looking at [`frontend/src/app/contexts/ThemeContext.tsx:77–79`](../frontend/src/app/contexts/ThemeContext.tsx):

```tsx
if (!isHydrated) {
  return <>{children}</>;   // ← renders children WITHOUT the Provider value
}
```

During the first render tick (`isHydrated = false`), `ThemeProvider` renders its children without wrapping them in `ThemeContext.Provider`. Any child that calls `useTheme()` during that tick will read `undefined` from the context and throw. `Settings.tsx:23` calls `useTheme()` unconditionally at the top of the component, so it throws on the first render, which React Router catches as an unhandled error and shows the error boundary.

The error fires twice (StrictMode double-invoke), confirming it is a render-time throw rather than an effect.

**Visible consequence:** The `/settings` route shows React Router's default error page. The user cannot access Profile, Notifications, Appearance, or Account settings at all.

### 11.2 "Delete Account" button actually logs out

In the Account section, the "Danger Zone" card has a button labelled nothing-but-Logout that calls `authService.logout()`. The surrounding copy says "Once you delete your account, there is no going back" — but the action is logout, not delete. The label and destructive framing are mismatched.

Source: [`frontend/src/app/pages/Settings.tsx:281–287`](../frontend/src/app/pages/Settings.tsx).

### 11.3 Profile "Save Changes" only writes to `localStorage`, not the API

`handleProfileUpdate` writes `{name, email}` to `localStorage.user` but never calls a backend endpoint. After a hard refresh or in another browser/device, the profile name reverts.

Source: [`frontend/src/app/pages/Settings.tsx:72–75`](../frontend/src/app/pages/Settings.tsx).

---

## 12. Topbar (shared — `Topbar.tsx`)

**Status: Mostly working — search is a keyword router, not a real search; profile menu absent**

### 12.1 Search navigates by keyword, not content

The search input only matches hardcoded keywords (`intern`, `resume`, `career`, `application`, `interview`, `linkedin`, `builder`) and navigates to the corresponding route. Pressing Enter on any other query navigates to `/internships`. There is no autocomplete, no live results, no search-across-content behaviour.

Source: [`frontend/src/app/components/Topbar.tsx:74–86`](../frontend/src/app/components/Topbar.tsx).

### 12.2 Notifications panel works correctly

Bell button opens a dropdown with 12+ unread notifications. "Mark all read" button is present. Notifications show correct titles, messages, and relative timestamps ("1d ago"). Expand-on-click for long messages works. No issues found.

### 12.3 No profile/user dropdown menu

The topbar right side shows the user's name ("John Peter") and an avatar initials badge, but neither is clickable as a menu. There is no dropdown for Profile, Switch Account, or Logout from the topbar. The only way to reach settings or log out is via the sidebar link to `/settings` (which is broken — see §11.1) or the Settings gear icon that navigates to `/settings`.

Source: [`frontend/src/app/components/Topbar.tsx:222–228`](../frontend/src/app/components/Topbar.tsx) — avatar is a plain `<div>`, not a button.

### 12.4 Topbar selector not found by class-name conventions

The DOM audit's topbar detector (`[class*="topbar"]`, `[class*="navbar"]`, `[class*="header"]`) returns `found: false` on every route. The topbar div has no semantic landmark (`<header>`) or class name containing those tokens — it uses `glass-card` and inline border styles. This is a minor accessibility/testability gap.

Source: [`frontend/src/app/components/Topbar.tsx:93`](../frontend/src/app/components/Topbar.tsx).

### 12.5 Notifications badge count correct (12 unread)

The backend returns 12 unread notifications; the badge shows `12` in the DOM. This matches.

---

## 13. Cross-cutting Issues

### 13.1 Every page makes duplicate API calls (StrictMode)

Observed on all routes: `/api/notifications`, `/api/auth/me`, and each page-specific endpoint each fire twice per navigation. This is React 18 StrictMode behaviour in development (effects run twice). No production impact, but it means the dev server processes double the requests and any non-idempotent side-effects (event logging, analytics) run twice per page view in dev.

### 13.2 `Topbar` not inside a `<header>` landmark

The topbar is a `<div>` with no ARIA role or `<header>` element. Screen readers and automated accessibility tools will not identify it as the page banner.

### 13.3 Sidebar nav links have no `aria-current`

The sidebar navigation renders route links as `<button>` elements (not `<a>`) and applies active styling via className, but does not set `aria-current="page"` on the active item.

### 13.4 `api.ts` double-normalises base URL

[`frontend/src/app/lib/api.ts:7–10`](../frontend/src/app/lib/api.ts) strips a trailing `/api` from `VITE_API_URL` then re-appends `/api`. If `VITE_API_URL` is set to `http://localhost:8000` (no `/api`), this correctly produces `http://localhost:8000/api`. If set to `http://localhost:8000/api`, it also produces `http://localhost:8000/api`. The logic is correct but fragile — a value like `http://localhost:8000/api/v2` would be corrupted.

---

## 14. Priority Ranking

### P0 — Broken functionality (pages/features do not work at all)

| # | Issue | Route | Source |
|---|-------|-------|--------|
| 1 | CORS failure blocks `GET /api/applications` — Applications board shows empty; Dashboard stats all zero | Dashboard, Applications, Internships | `backend/app/config.py:135`, `ENVIRONMENT` env var |
| 2 | Settings page crashes with `useTheme must be used within a ThemeProvider` — route is unusable | Settings | `ThemeContext.tsx:77`, `Settings.tsx:23` |

### P1 — Feature works but with significant data or UX gaps

| # | Issue | Route | Source |
|---|-------|-------|--------|
| 3 | `POST /api/resume/career-analysis` returns `_error: true` — Dashboard Resume Skills card always empty | Dashboard | Backend AI path; `Dashboard.tsx:116` |
| 4 | All Career Paths show identical salary (`₹6-20 LPA`), growth (`+18%`), and positions (12,000) — clearly hardcoded | Career Paths | Backend `GET /api/career/paths` response |
| 5 | No error message on Applications load failure — user sees empty board with no explanation | Applications | `ApplicationsTracker.tsx:524` |
| 6 | "Delete Account" button in Settings calls logout, not account deletion — dangerous label mismatch | Settings | `Settings.tsx:283` |
| 7 | Profile Save Changes writes only to localStorage, not the API — changes are lost on refresh | Settings | `Settings.tsx:72` |

### P2 — Degraded experience, feature still usable

| # | Issue | Route | Source |
|---|-------|-------|--------|
| 8 | Dashboard stat cards always show empty `change` delta — "from last month" label misleads | Dashboard | `Dashboard.tsx:85` |
| 9 | Interview Prep "Best Score" shows `—`; category cards show `—` question counts on load | Interview Prep | `InterviewPrep.tsx:63`, `204` |
| 10 | `GET /api/linkedin/latest` never called on mount — returning users see no prior analysis | LinkedIn Analyzer | `services.ts:222` |
| 11 | No profile/user dropdown in topbar — no quick access to logout or profile from any page | Topbar | `Topbar.tsx:222` |
| 12 | Internship "Save" button always enabled because saved-applications check fails (CORS) | Internships | `Internships.tsx` |
| 13 | 11 interview sessions all stuck `in_progress` with null scores — `complete` flow never called | Interview Prep | Backend / `InterviewPrep.tsx:122` |

### P3 — Cosmetic / polish

| # | Issue | Route | Source |
|---|-------|-------|--------|
| 14 | Search is a keyword page-router, not content search | Topbar | `Topbar.tsx:74` |
| 15 | "BULLET REWRITER" is all-caps, inconsistent style | Resume Analyzer | — |
| 16 | "AI Interview Coach" badge shows `?? Coming Soon` (broken emoji prefix) | Interview Prep | `InterviewPrep.tsx:449` |
| 17 | Several internship listings show company name as literal "Company" | Internships | Backend scraper data |
| 18 | Topbar has no `<header>` landmark; sidebar links lack `aria-current` | All | `Topbar.tsx:93` |
| 19 | Resume Builder preview shows hardcoded placeholder name/email on first load | Resume Builder | `ResumeBuilder.tsx` |
| 20 | Double API calls on all routes (React StrictMode dev behaviour) | All | Dev-only |
