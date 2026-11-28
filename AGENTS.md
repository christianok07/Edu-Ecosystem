# Edu-Ecosystem — Agent Instructions

These instructions apply to all agents working in this repository. `docs/api-contract.md` is the canonical integration contract. Do not alter agreed architecture, endpoints, response shapes, or domain rules without proposing the change and receiving approval.

## 1. Product goal
Build a hackathon MVP for one seeded Probability & Statistics module. The platform:
- Lets students study supplied lecture slides and highlight terms.
- Records confusion signals and diagnoses prerequisite gaps using a branching concept graph.
- Provides evidence-grounded bridge explanations.
- Offers prerequisite-qualified peer suggestions.
- Tracks assessment mastery and XP and visualizes progress in an interactive 2D skill tree.
- Gives lecturers privacy-preserving aggregate confusion analytics.
- Supports a repeatable demo with seeded students and simulated events.

The end-to-end demo path is: study slide → flag confusion/highlight a term → diagnose → bridge explanation with verified slide evidence or explicit insufficient-material result → peer suggestions → assessment → mastery/XP/unlock → skill tree → lecturer aggregate view.

## 2. Canonical technology stack
- Frontend: React, Vite, TypeScript, Tailwind CSS.
- Skill tree: Phaser 3, only for rendering/interacting with the concept DAG.
- Backend: Python, FastAPI.
- Persistence: SQLite via Python built-in `sqlite3`.
- Graph: NetworkX `DiGraph` representing a DAG.
- Backend tests: pytest and FastAPI TestClient.
- Frontend calls backend through one typed API client: `frontend/src/api/client.ts`.
- Vite proxies `/api` to `http://localhost:8000`.
- AI: provider-independent service boundary with deterministic evidence-based fallback. An external provider is optional and may be enabled through environment configuration only.

## 3. Architecture invariants
1. **API prefix:** Use `/api`, not `/api/v1`.
2. **Graph semantics:** `A -> B` means A is a prerequisite of B. The graph is a DAG and may branch. Use graph traversal, not hard-coded chain assumptions.
3. **Mastery threshold:** `MASTERY_THRESHOLD = 0.80` is defined once in backend configuration. Scores are in `[0.0, 1.0]`.
4. **Missing mastery:** A missing record is not demonstrated mastery and is below threshold for diagnosis, unlocking and peer eligibility.
5. **Diagnosis:** Without a recognized relevant highlight, diagnose the requested slide topic using all transitive prerequisite ancestors: report `prerequisite_gap` with all unmet ancestors and the earliest unmet ancestor as focus, `current_topic_support` when only the topic is below threshold, or `no_prerequisite_gap` when topic and ancestors are mastered. Recognize highlights only by case-insensitive exact normalized seeded IDs, names, or aliases. A recognized highlight is relevant when it is the topic, an ancestor, or is mentioned as a whole phrase in the selected slide. Diagnose its own ancestors; use `highlighted_concept_support` when those ancestors are mastered but it is below threshold. A mastered highlight falls back to the original topic diagnosis. A mentioned non-ancestor may be investigated but must never be described as the topic's prerequisite. Responses retain existing diagnosis fields and add topic, recognized highlight, investigated concept, and relationship fields.
6. **Peer eligibility:** Candidate must be another seeded student, opt in to mentoring, be available, have remaining configured active-mentoring capacity, and have assessment-backed mastery >= 0.80 for the diagnosed support concept (`focus_concept_id`) and every transitive prerequisite ancestor of that support concept. Self-reported or missing mastery does not qualify. Rank deterministically by mean demonstrated mastery across those concepts (descending), focus mastery (descending), active mentoring load (ascending), XP (descending), then stable user ID ascending. Return an eligibility reason and load/capacity fields.
7. **Unlock states:** Root concepts are unlocked if not mastered. A non-mastered concept is unlocked when all direct prerequisites are mastered; otherwise locked. A concept with mastery >= threshold is mastered. Backend derives these states.
8. **Grounding scope:** Retrieval can use only supplied seed slides for the investigated concept and its prerequisite ancestors. It must never retrieve downstream or unrelated concepts as support. A selected slide can establish that a non-ancestor highlight is mentioned, but cannot expand citation scope. Prefer evidence related to diagnosed focus while considering investigated-concept material as appropriate.
9. **Evidence:** Never fabricate slide IDs, numbers, citations, quotes, or source content. Validate citations against actual retrieved slide records. If evidence is inadequate, return `no_matching_material`, empty citations and an explicit limitation. Deterministic fallback follows identical rules.
10. **Privacy:** Internal confusion events may retain demo-user linkage for diagnosis. Lecturer-facing pulse and dashboard must contain only aggregates, not student IDs or individual event records.
11. **Source of truth:** Backend owns graph/diagnosis, mastery, XP, unlocks, confusion data, and peer eligibility. Frontend must not independently reimplement these domain rules. Frontend may hold UI state and cached responses.
12. **Mock-first frontend:** A contract-faithful mock adapter is permitted for UI development before backend availability. Keep it isolated behind the typed API client; once live integration is ready, frontend uses backend responses and does not calculate domain truth independently. Mock data should be repeatable and clearly separated.
13. **Repeatability:** Seed data, assessment results, diagnosis, peer ranking, demo simulation and reset should be deterministic where practical.
14. **Scope:** No LMS integrations, production auth, real-time multiplayer, messaging, full transcription, university-wide graph extraction, vector database, or complex deployment unless expressly approved. Peer matches are suggestions, not scheduling/messaging.
15. **Mentor reward:** Peer matches and starting a peer-help intervention award no XP. Award peer-help XP only once after a successful recorded completion. A successful completion awards the learner 25 XP and mentor 40 XP, and grants the mentor badge once. Failed or duplicate completion requests award nothing further. This demo workflow records support outcomes only; it adds no chat, scheduling, or real-time communication.
16. **Assessment-backed progression:** `student_mastery` stores evidence provenance. Assessment submissions set provenance to `assessment`; self-reported scores are not demonstrated mastery and cannot unlock concepts or qualify mentors. Assessment XP is 20 XP per newly correct question, plus a one-time 60 XP concept mastery bonus on the first threshold crossing. XP awards have unique idempotency keys.
17. **Maintainability:** Small modules, clear responsibilities, typed boundaries and restrained dependencies. Do not overengineer.
18. **Testing:** Run relevant checks and report actual results. Do not claim tests pass unless they have been run.

## 4. Repository layout
Use the structure below unless a change is proposed and approved:

```text
Edu-Ecosystem/
├── AGENTS.md
├── README.md
├── .gitignore
├── docs/
│   └── api-contract.md
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── db.py
│   │   ├── models.py
│   │   ├── schemas.py
│   │   ├── seed_data.py
│   │   ├── services/
│   │   │   ├── graph_service.py
│   │   │   ├── retrieval_service.py
│   │   │   ├── llm_service.py
│   │   │   ├── peer_matching.py
│   │   │   └── assessment_service.py
│   │   └── routers/
│   │       ├── modules.py
│   │       ├── slides.py
│   │       ├── confusion.py
│   │       ├── interventions.py
│   │       ├── dashboard.py
│   │       ├── peers.py
│   │       ├── assessments.py
│   │       └── demo.py
│   ├── tests/
│   └── ...
└── frontend/
    ├── index.html
    ├── package.json
    ├── vite.config.ts
    └── src/
        ├── App.tsx
        ├── api/
        │   ├── client.ts
        │   └── mockData.ts
        ├── types/
        │   └── api.ts
        ├── pages/
        ├── components/
        └── game/
            ├── SkillTreeCanvas.tsx
            └── SkillTreeScene.ts
```

For the approved peer/progression contract, the backend may also use `app/services/xp_service.py`, `app/routers/progress.py`, and `app/routers/users.py` as small additive modules. Agents may refine component boundaries within this structure, but must not silently move the agreed major responsibilities.

## 5. Responsibilities and coordination
- **Codex:** Primary backend, graph/domain logic, database, API, tests and backend integration support.
- **Antigravity:** Primary frontend/UI, frontend architecture, screens, UI interactions and client-side presentation.
- **ChatGPT/project owner workflow:** Reconcile proposals, maintain contract, approve changes, assign milestones, review results and control commits.
- Both agents inspect repository instructions and contract before work.
- Never have both agents edit the same files concurrently.
- Agent work is restricted to the milestone/task assigned. Do not silently proceed to the next milestone.

## 6. Implementation milestones
These are the implementation checkpoints, not a replacement for the collaborative planning workflow.

- **M1 — Backend Foundation (Codex):** Backend scaffold/configuration, SQLite schema and initialization, deterministic seed data, health endpoint, basic tests, backend startup verification.
- **M2 — Backend Logic/API (Codex):** DAG and diagnosis, grounded retrieval and provider abstraction/fallback, confusion flow and privacy-safe aggregates, peer matching, assessments/mastery/XP, routes and tests. Finalize and document XP rules in implementation and tests before frontend integration.
- **M3 — Learner UI (Antigravity):** Frontend scaffold, typed API contract/types and isolated mock adapter as needed, navigation/shell, slide viewer, term highlighting, confusion flow and bridge UI.
- **M4 — Learning Interactions (Antigravity, Codex for backend integration support):** Phaser tree, concept detail, assessment flow, peer suggestions, server-driven mastery/XP/unlocks and frontend integration.
- **M5 — Lecturer Dashboard & Demo (coordinated):** Anonymous dashboard, demo simulation/reset controls, polish, build/tests, end-to-end verification and README.

## 7. Workflow at each milestone
1. Owner supplies the exact milestone/task prompt and scope.
2. Assigned agent inspects relevant files and implements only that task.
3. Agent runs appropriate tests/build checks and reports files changed, commands, actual results, limitations and next step.
4. Owner reviews with ChatGPT, verifies, and commits a stable checkpoint.
5. Move forward only after approval.

## 8. Agent completion report
At the end of assigned work, report:
- Summary
- Files changed
- Commands run
- Test/build results (actual)
- Known issues or contract proposals
- What is ready next (do not implement next milestone)
