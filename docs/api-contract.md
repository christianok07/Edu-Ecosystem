# Edu-Ecosystem — API Contract

This document is the integration source of truth for the hackathon MVP. All coding agents must follow it. Propose changes before modifying this contract or diverging from it.

## 1. Conventions

- API prefix: `/api` (not `/api/v1`).
- JSON request and response bodies.
- IDs are stable strings for users and concepts; seeded slides and assessments may use integer IDs.
- Mastery is represented as a decimal from `0.0` to `1.0`; the frontend displays percentages.
- The single mastery threshold is `0.80`.
- Unknown or missing mastery records count as not demonstrated (below threshold).
- Dates/times are ISO 8601 strings.
- Errors use FastAPI's standard `{ "detail": "..." }` shape.
- The backend owns diagnosis, matching, XP, mastery, and graph states. The frontend displays returned values.

## 2. Seeded demo

### Concepts
Use stable concept IDs:
- `prob_basics` — Probability Basics
- `pdf` — Probability Density Function (PDF)
- `cdf` — Cumulative Distribution Function (CDF)
- `expected_value` — Expected Value
- `variance` — Variance

### Prerequisite edges
An edge `prerequisite_id -> dependent_id` means the prerequisite must be mastered to unlock the dependent.

Canonical initial edges:
1. `prob_basics -> pdf`
2. `pdf -> cdf`
3. `prob_basics -> expected_value`
4. `pdf -> expected_value`
5. `expected_value -> variance`

This is a DAG with branching. The graph service must support arbitrary DAG traversal within this seeded scope, not hardcoded chain behavior.

### Slide seed
Seed 10 slides, two per concept, with content, key terms and concept links. Seed content should be internally consistent with the concept graph. Seeded and lecturer-uploaded persisted slide content may support explanations; all cited excerpts and their source metadata must be validated against the slide repository.

### Lecturer PDF uploads
Phase 8 supports text-based PDF uploads to a module. The lecturer selects an existing concept in that module's supported graph as the fallback for page classification; each page is then classified independently where deterministic evidence is sufficient. Uploaded pages retain their existing slide IDs, original page references, and AI Tutor citations. In addition, every uploaded document has one separate dynamic learning node with a stable ID derived from its persisted document ID, the original filename without its `.pdf` extension as the visible node title, the generated summary as its description, and its associated page slide IDs. The generated/inferred topic title is analysis metadata, not the visible learning-node title. The original five course concepts and graph edges remain unchanged. The backend stores the original filename, uploader, byte size, page count, SHA-256 hash, timestamp, PDF bytes, and one persisted slide row per source page. Blank pages retain their original page numbers. The upload limit is 10 MiB and 50 pages. Encrypted, malformed, or image-only PDFs are rejected; OCR is not supported.

Document analysis uses the configured Groq provider only when `LLM_PROVIDER=groq`; otherwise a deterministic extractive fallback selects coherent lecture sentences across the document. Both paths require 3–5 complete, readable prose sentences grounded in the supplied pages. Corrupted or insufficient text is stored as `Summary unavailable` with `analysis_source: unavailable` and a lecturer-visible `analysis_diagnostics` reason; raw extracted text is never used as the summary. Diagnostics distinguish missing configuration, authentication failures, rate limits, unavailable model/endpoint, network or timeout failures, malformed/incomplete responses, and grounding/readability rejection without including credentials or raw provider bodies. A fallback is labeled `deterministic`, including a reason when Groq failed or was not selected. The visible learning-node title remains the original filename without `.pdf`; an analysis topic title is metadata only. Uploading/viewing never awards mastery or XP.

Uploaded-document assessments are created only when grounded questions pass validation. Groq questions have four distinct lecture-related choices, a non-generic topic-specific stem, one validated correct answer, and a verbatim supporting excerpt whose PDF page number is derived from stored page text. Rejected candidates produce a lecturer-visible diagnostic; no invalid questions are persisted. Deterministic mode does not create uploaded-document assessment questions because a safe, non-copying understanding question cannot be guaranteed by the extractive fallback; assessment generation is reported unavailable until Groq returns a valid question. Generic legacy questions without verifiable evidence are retired using an additive `is_active` flag. Retirement preserves assessment results and earned XP while removing those questions from listing and submission. Seeded concept assessments remain active and unchanged. `GET /api/assessments` continues to omit correct answers and supporting evidence.

`POST /api/modules/{module_id}/documents/{document_id}/regenerate-analysis` accepts multipart field `lecturer_id` for a seeded lecturer persona. It reanalyzes the persisted page text and returns `{ document_id, summary, analysis_source, analysis_diagnostics, assessment_diagnostics, assessment_status, assessment_count }`. It does not re-upload or alter the PDF, slides, filename, graph relationships, mastery, assessment results, XP, or confusion history. Invalid legacy summaries are replaced at initialization with `Summary unavailable` plus a diagnostic reason. If assessment results exist, history is retained; invalid legacy questions are deactivated and not replaced, while valid attempted questions remain active. Otherwise unattempted questions are atomically replaced with newly validated questions. An unavailable assessment returns count zero and cannot be submitted for mastery or XP.

Document prerequisite links are persisted as either `suggested` or `confirmed`. Suggestions require textual evidence of dependency; upload order and filenames are not evidence. Suggested links are shown separately and do not affect unlocking. Only lecturer-confirmed links enter the operational prerequisite DAG and gate dependent learning nodes. Confirmation rejects cycles. New uploads may add suggestions but do not replace confirmed links.

Seeded slide response fields remain unchanged. `GET /api/slides` and the AI Tutor use persisted seeded and uploaded slides. Re-uploading the same PDF hash to the same module is rejected with HTTP 400; the same bytes may be uploaded to a different module.

### Users
Seed four students and one lecturer for demonstration. The user list may include role and XP for the demo switcher. Do not expose student identities in lecturer confusion aggregates.
`GET /api/users` may include the additive `mentor_opt_in` and `is_available` booleans. `PATCH /api/users/{user_id}/mentor-preferences` accepts both booleans for a student:
```json
{ "mentor_opt_in": true, "is_available": true }
```
It returns `{ "user_id": "maya", "mentor_opt_in": true, "is_available": true }`. Seeded mastery scores are mock assessment-backed results; the database records mastery provenance so self-reported scores never count as demonstrated mastery. Mentoring capacity defaults to 2 active interventions per mentor and is configurable with `MENTORING_CAPACITY`.

### Assessments
Seed five multiple-choice questions per concept (25 total). The API must not reveal correct answers before submission.

## 3. Core diagnosis and graph rules

### Diagnosis
For a slide/topic concept without a recognized highlight:
1. Obtain all prerequisite ancestors, including every branch, without duplicates.
2. Treat missing mastery as below 0.80.
3. If any ancestor is below threshold, classify as `prerequisite_gap`. Return all unmet ancestor concepts and choose a deterministic focus (the earliest unmet ancestor in topological order).
4. If all ancestors are mastered but topic mastery is below 0.80, classify as `current_topic_support`.
5. If the topic and all ancestors are mastered, return `no_prerequisite_gap`.

Recognize a highlighted term only by a case-insensitive exact match after punctuation/whitespace normalization against a seeded concept ID, concept name, or alias. Do not use partial substring matching; ambiguous matches are unrecognized. A recognized concept is relevant if it is the slide topic, a transitive prerequisite of the topic, or its name/ID/alias appears as a whole phrase in the slide title, content, or key terms. A recognized but unrelated concept is reported as such and does not change topic diagnosis. A concept mentioned on the slide but not in the topic's prerequisite ancestors may be investigated, but must never be described as a prerequisite of the topic.

For a relevant recognized highlight, diagnose that concept and all its own prerequisite ancestors using the same threshold and graph traversal. If any ancestor is below threshold, return `prerequisite_gap` and focus the earliest unmet ancestor. If its ancestors are mastered but the highlighted concept is below threshold, return `highlighted_concept_support` and focus that concept. If the highlighted concept is mastered, diagnose the original slide topic normally; mastery of the highlight does not clear confusion about the topic. With no recognized relevant highlight, retain the original topic diagnosis. The existing `focus_concept_id` remains the diagnosis focus. Add `topic_concept_id` (original topic), nullable `recognized_highlighted_concept_id`, `investigated_concept_id`, and `highlight_relationship`. Relationship values are `not_provided`, `unrecognized`, `ambiguous`, `unrelated`, `same_topic`, `prerequisite`, and `mentioned_non_prerequisite`.

### Peer eligibility
For the diagnosed support concept (`focus_concept_id`):
- A peer must have role `student`, must not be the requester, must have opted in (`mentor_opt_in=true`), be available (`is_available=true`), and have fewer active interventions than the configured capacity.
- The peer must have assessment-backed mastery >= 0.80 for the diagnosed support concept and every transitive prerequisite ancestor of that support concept. Self-reported, missing, or below-threshold mastery fails eligibility.
- `required_concepts` is the support concept's transitive ancestors in topological order followed by the support concept. Return those concepts and a transparent reason for eligibility.
- Sort deterministically by: mean demonstrated mastery across `required_concepts` (descending), diagnosis-focus mastery (descending), current active mentoring load (ascending), XP (descending), then ID ascending.

Mentor availability and opt-in are filters, not substitutes for mastery. Current load is the count of active peer-help interventions. A match is only a suggestion and consumes no capacity until a peer-help intervention is started. The `GET /api/peers/match` response keeps its existing fields; `current_mentoring_load` and `mentoring_capacity` are additive match fields.

### Skill-tree state
For each concept:
- `mastered`: own mastery >= 0.80.
- `in_progress`: mastery is greater than 0 and below 0.80, and every direct prerequisite is mastered (root nodes qualify).
- `unlocked`: mastery is missing or 0 and every direct prerequisite has >= 0.80 mastery (root nodes are unlocked).
- `locked`: at least one direct prerequisite is below 0.80.
- Include mastery score, state, and graph coordinates if used for rendering.
- Backend calculates this state; frontend does not reimplement it.

## 4. Retrieval and grounding

- Retrieve slides only from the investigated concept and its prerequisite ancestors.
- Prefer material tied to the diagnosed support target when there is a prerequisite gap, while including relevant investigated-concept material where appropriate.
- A slide that merely mentions a non-prerequisite highlighted concept establishes relevance but does not expand citation scope.
- Deterministic retrieval; no vector database.
- Retrieve at most three relevant slides for a bridge explanation.
- When `highlighted_term` is supplied, identify direct-support slide excerpts separately from prerequisite-focus context. Direct-support excerpts must substantively contain the selected term or the meaningful terms in a custom question; incidental token overlap is insufficient.
- A prerequisite-focus slide may inform diagnosis and recommendations, but it must not be used as evidence that the highlighted term itself is explained. For a highlighted-term/question request, the explanation provider and lecture citations use only direct-support excerpts. Prerequisite recommendations remain separate.
- Grounded citations must point to real persisted slide IDs and be verifiable against the stored slide content. Uploaded-slide citations also include the persisted document ID, original filename, and original PDF page number.
- If highlighted text is supplied, retrieval must evaluate whether it is actually supported by retrieved content. If no adequate evidence exists, return `no_matching_material`, empty citations, and a clear explanation that the supplied module materials do not substantiate the request.
- AI provider abstraction is optional for the MVP, and must support a deterministic fallback. The fallback must use the same evidence rules.
- External LLM use (if enabled) must be configured by environment variables; never hardcode keys. Validate citations against the retrieved slide IDs and fall back on provider failure or invalid output.
- Never fabricate excerpts, slide references, or facts.

## 5. API endpoints

### Health
`GET /api/health`

Response:
```json
{ "status": "ok", "llm_provider": "deterministic" }
```
`llm_provider` describes the active provider or fallback.

### Demo users
`GET /api/users`

Response: array of demo user objects:
```json
[
  { "id": "alex", "name": "Alex Chen", "role": "student", "xp": 120, "avatar_color": "#..." }
]
```
The sample object is illustrative. Seeded user IDs/names may be adjusted in seed data, but must remain stable once UI integration begins.

### Slides
`GET /api/slides`
Optional query parameters: `module_id`, `concept_id`. Both filters may be supplied together. Unknown module or concept IDs return 404. Results are ordered by module ID, then module slide order, then stable slide ID.

Response array:
```json
[
  {
    "id": 1,
    "slide_number": 1,
    "concept_id": "prob_basics",
    "title": "Sample Spaces",
    "content_md": "...",
    "key_terms": ["sample space", "event"]
  }
]
```

Seeded slides retain exactly the fields above. Uploaded slides include the same fields plus verified source metadata:
```json
{
  "id": 11,
  "slide_number": 11,
  "concept_id": "pdf",
  "title": "lecture.pdf — page 1",
  "content_md": "Text extracted from the PDF page.",
  "key_terms": [],
  "document_id": "server-generated document ID",
  "document_name": "lecture.pdf",
  "page_number": 1
}
```

### Modules and lecturer PDF documents
`GET /api/modules`

Returns available modules with stable IDs:
```json
[
  { "id": "probability_statistics", "title": "Probability and Statistics" }
]
```

`POST /api/modules/{module_id}/documents`

Accepts `multipart/form-data` fields `file` (PDF), `concept_id` (an existing seeded concept, used as the fallback page classification), and `lecturer_id` (a seeded lecturer persona). The lecturer ID check is a demo persona check, not authentication. The server generates document, learning-concept, and slide IDs; clients must not submit IDs or page numbers. Each page is classified deterministically from its extracted text and supported concept vocabulary; short continuation fragments may inherit a nearby confidently classified page, including across a short run of continuation pages. Ambiguous pages retain the submitted concept. The classifier recognizes Probability Basics topics including axioms, sample spaces, classical, geometric, and conditional probability. The filename is not classification evidence, and probability wording alone or a bare `PDF` abbreviation does not identify the probability-density concept. This is a small rule-based classifier for the seeded graph: terminology outside its supported signals or genuinely ambiguous pages can retain an incorrect lecturer fallback and should be reviewed. The document retains the submitted concept while each slide stores its own assigned concept. Uploaded slides are appended after the module's current slides; `slide_number` is the module ordering and `page_number` is the original 1-based PDF page. The response also includes `learning_concept_id`, `topic_title`, `summary`, `analysis_source`, and prerequisite relationships.

Response (`201 Created`):
```json
{
  "document": {
    "id": "a server-generated stable document ID",
    "module_id": "probability_statistics",
    "concept_id": "pdf",
    "original_filename": "lecture.pdf",
    "uploader_id": "lecturer",
    "file_size": 12345,
    "page_count": 2,
    "sha256": "64-character lowercase SHA-256 hex digest",
    "uploaded_at": "2026-11-29T12:00:00+00:00",
    "learning_concept_id": "uploaded_stable_document_uuid",
    "topic_title": "Extractive topic title from the lecture text",
    "summary": "A concise analysis based on available document text.",
    "analysis_source": "deterministic",
    "prerequisite_relationships": []
  },
  "slides": [
    { "id": 11, "slide_number": 11, "page_number": 1, "concept_id": "pdf", "title": "lecture.pdf — page 1" },
    { "id": 12, "slide_number": 12, "page_number": 2, "concept_id": "pdf", "title": "lecture.pdf — page 2" }
  ]
}
```

Re-uploading the same SHA-256 content to the same module returns HTTP 400 and creates no rows. Unknown modules return 404, unsupported concepts return 422, invalid lecturer personas return 400, oversized files return 413, and invalid/encrypted/image-only PDFs return 422. Document/page/learning-node/assessment writes are atomic.

`POST /api/modules/{module_id}/documents/{document_id}/reclassify`

Accepts `multipart/form-data` with `lecturer_id` (a seeded lecturer persona). It re-extracts the already stored PDF and updates the concept assignment on its existing slide rows in place. The response contains `document_id` and the page slide summaries (`id`, `slide_number`, `page_number`, `concept_id`, `title`). Repeated calls are idempotent; document IDs, slide IDs, content, source page numbers, and order are preserved. Unknown modules/documents return 404; invalid lecturer personas return 400. Classification limitations and fallback behavior are the same as for upload.

`GET /api/modules/{module_id}/documents`

Returns document metadata and page counts for the module. It never returns the stored PDF bytes. Unknown modules return 404.

`PATCH /api/modules/{module_id}/prerequisites/{edge_id}/confirm`

Accepts JSON `{ "lecturer_id": "lecturer" }` for a seeded lecturer persona. Confirms one suggested document prerequisite; a confirmed relationship enters the student DAG and affects unlocks. Returns relationship metadata (`edge_id`, prerequisite/dependent document and concept IDs/titles, `status`, `source`, and evidence). Unknown module/edge returns 404, invalid persona returns 400, and a cycle returns 422. This demo identity check is not production authentication.

```json
[
  {
    "id": "a server-generated stable document ID",
    "module_id": "probability_statistics",
    "concept_id": "pdf",
    "original_filename": "lecture.pdf",
    "uploader_id": "lecturer",
    "file_size": 12345,
    "page_count": 2,
    "sha256": "64-character lowercase SHA-256 hex digest",
    "uploaded_at": "2026-11-29T12:00:00+00:00",
    "learning_concept_id": "uploaded_stable_document_uuid",
    "topic_title": "Extractive topic title from the lecture text",
    "summary": "A concise analysis based on available document text.",
    "analysis_source": "deterministic",
    "prerequisite_relationships": []
  }
]
```

### Concept graph
`GET /api/concepts/graph?user_id=alex`

Response:
```json
{
  "threshold": 0.8,
  "nodes": [
    {
      "id": "prob_basics",
      "title": "Probability Basics",
      "mastery": 0.85,
      "state": "mastered",
      "tree_x": 0.1,
      "tree_y": 0.5
    }
  ],
  "edges": [
    { "source": "prob_basics", "target": "pdf" }
  ]
}
```
`mastery` may be null or 0.0 for unassessed concepts, but unassessed must not be treated as mastered. `state` is `locked`, `unlocked`, `in_progress`, or `mastered`, derived by the backend from assessment-backed mastery and confirmed prerequisites. Uploaded learning nodes add `source_type: uploaded`, `document_id`, `module_id`, `slide_ids`, and `analysis_source` fields to the normal concept node. Their `title` is the original PDF filename with only the `.pdf` extension removed; their `summary` remains the document analysis. Confirmed prerequisites appear in `edges`. If suggestions exist, an additive `suggested_edges` array includes `edge_id`, `source`, `target`, `source_type`, and evidence; suggestions do not affect node state until confirmed and are not drawn as skill-tree connections.

### Confusion submission and intervention
`POST /api/confusion`

Request:
```json
{
  "user_id": "alex",
  "slide_id": 5,
  "concept_id": "cdf",
  "highlighted_term": "CDF"
}
```
`highlighted_term` may contain text selected from the slide or an editable custom term/question. The request shape is unchanged; a custom question is still sent through this existing field. Diagnosis continues to recognize concepts only by the existing exact seeded-name/ID/alias rules; custom question text does not create or alter graph relationships.

Response:
```json
{
  "event_id": 1,
  "diagnosis": {
    "type": "prerequisite_gap",
    "focus_concept_id": "pdf",
    "unmet_prerequisite_ids": ["pdf"],
    "topic_concept_id": "cdf",
    "recognized_highlighted_concept_id": "cdf",
    "investigated_concept_id": "cdf",
    "highlight_relationship": "same_topic"
  },
  "intervention": {
    "grounded_status": "grounded",
    "explanation_md": "...",
    "citations": [
      { "slide_id": 3, "slide_number": 3, "title": "...", "excerpt": "..." }
    ],
    "explanation_source": "lecture_grounded",
    "learning_recommendations": []
  }
}
```
`grounded_status` values remain `grounded` or `no_matching_material` and describe whether the supplied lecture material supports the explanation. `explanation_source` is one of `lecture_grounded`, `additional_ai`, or `unavailable`. Existing lecture-grounded explanations use `lecture_grounded`; responses with no matching lecture material currently use `unavailable`.

Citation `slide_id`, `slide_number`, `title`, and `excerpt` are validated against the persisted slide repository. For uploaded pages only, a citation additionally includes `document_id`, `document_name`, and `page_number`; `page_number` is the original 1-based PDF page. Seeded-slide citations retain their existing fields. For highlighted-term or question requests, citations refer only to direct-support excerpts; prerequisite-focus material remains separate context and is not cited as evidence for the selected term.

Example uploaded-page citation:
```json
{
  "slide_id": 11,
  "slide_number": 11,
  "title": "density-week.pdf — page 1",
  "excerpt": "A probability density function uses a normalizing constant.",
  "document_id": "server-generated document ID",
  "document_name": "density-week.pdf",
  "page_number": 1
}
```

A future supplemental AI explanation may use `grounded_status: "no_matching_material"` with `explanation_source: "additional_ai"`. Such an explanation must be clearly labelled as additional AI-generated material, must not imply that it appears in the lecture notes, and must return no lecture citations. An unavailable response must not invent citations or unsupported facts and must state that no reliable explanation is available.

`learning_recommendations` is currently an empty array. When populated in a later task, each item contains `concept_id` (nullable), `concept_name`, `reason`, `in_course_graph`, `has_lecture_material`, `slide_ids` (verified slide IDs only), and `is_additional_material`. These fields do not change diagnosis, mastery, unlocks, XP, or other progression state.

When no lecture evidence is sufficient, citations must be empty and the response must state that the supplied material does not substantiate the request, including when a future supplemental explanation is provided. `diagnosis.type` can be `prerequisite_gap`, `current_topic_support`, `highlighted_concept_support`, or `no_prerequisite_gap`. Existing request fields, diagnosis fields, citations, and `grounded_status` remain unchanged; the new intervention fields are additive. `focus_concept_id` remains the diagnosis focus and peer-support target.

### Confusion pulse
`GET /api/confusion/pulse`

Response:
```json
{
  "total_events": 8,
  "simulated_event_count": 5,
  "genuine_event_count": 3,
  "by_slide": [{ "slide_id": 3, "count": 5, "simulated_count": 3, "genuine_count": 2 }],
  "by_concept": [{ "concept_id": "pdf", "count": 5, "simulated_count": 3, "genuine_count": 2 }]
}
```
Aggregates only. Do not include user IDs or individual event payloads. The simulated/genuine fields are additive and split persisted events by `confusion_events.is_simulated`; this includes the five seeded demo events as simulated. Per-slide and per-concept rows carry the same split.

### Lecturer dashboard
`GET /api/dashboard/summary`

Optional `document_id` filters confusion aggregates to slide IDs belonging to that uploaded PDF. Unknown document IDs return 404. The response contains only aggregate counts.

Response shape:
```json
{
  "total_events": 8,
  "simulated_event_count": 5,
  "genuine_event_count": 3,
  "by_slide": [],
  "by_concept": [],
  "top_terms": [],
  "cohort_mastery": []
}
```
No identifiable student confusion records are returned. `by_slide` rows include total, simulated, genuine, prerequisite-gap, and direct-confusion event counts. `by_concept` rows include those diagnosis totals, simulated and genuine counts, plus distinct `prerequisite_gap_student_count` and `direct_confusion_student_count`; these are counts only and never include identities. The dashboard excludes hidden classroom simulation personas from cohort mastery.

### Peer matching
`GET /api/peers/match?user_id=alex&concept_id=expected_value`

Optional query parameters `slide_id` and `highlighted_term` let matching repeat the same server-side recognition and diagnosis used by confusion submission. Existing requests without them retain topic-based diagnosis.
The `diagnosis` object retains its existing fields and includes the same additive topic, recognized-highlight, investigated-concept, and relationship fields as `POST /api/confusion`.

Response:
```json
{
  "diagnosis": {
    "type": "prerequisite_gap",
    "focus_concept_id": "pdf",
    "topic_concept_id": "expected_value",
    "recognized_highlighted_concept_id": null,
    "investigated_concept_id": "expected_value",
    "highlight_relationship": "not_provided"
  },
  "required_concepts": ["prob_basics", "pdf"],
  "matches": [
    {
      "user_id": "maya",
      "name": "Maya Lin",
      "mastery_by_concept": { "prob_basics": 0.95, "pdf": 0.9 },
      "reason": "Assessment-backed mastery of the diagnosed support concept and all its required prerequisites; available, opted in, and within mentoring capacity.",
      "current_mentoring_load": 0,
      "mentoring_capacity": 2
    }
  ]
}
```
The response must never include a peer who fails any required mastery check. Match results are demo data, not a real messaging or booking service.

The `current_mentoring_load` and `mentoring_capacity` fields are additive. Existing response fields remain unchanged. Capacity comes from the configurable `MENTORING_CAPACITY` setting and applies to active interventions.

### Peer-help completion
`POST /api/peer-help`

Request:
```json
{ "user_id": "alex", "mentor_id": "maya", "concept_id": "expected_value", "slide_id": 8, "highlighted_term": "PDF" }
```

`slide_id` and `highlighted_term` are optional and let the endpoint reproduce highlight-aware diagnosis. Creates an active demo peer-help intervention only if `mentor_id` is currently eligible for the requester's diagnosed support target and has capacity. Response:
```json
{ "intervention_id": 1, "status": "active", "mentor_id": "maya", "focus_concept_id": "pdf" }
```
Creating an intervention awards no XP. It records assignment state and does not provide chat, scheduling, or real-time interaction.

`POST /api/peer-help/{intervention_id}/complete`

Request:
```json
{ "successful": true }
```

Response:
```json
{
  "intervention_id": 1,
  "status": "completed",
  "successful": true,
  "learner_xp_earned": 25,
  "mentor_xp_earned": 40,
  "mentor_badge_awarded": true
}
```
`successful=false` closes the intervention without rewards. Completion is idempotent: repeated requests never grant additional XP or badges. A `peer_mentor` badge is awarded once after the mentor's first successful intervention.

### Student progress
`GET /api/students/{student_id}/progress`

Returns the student's total XP, mastered/unlocked/in-progress/locked concept IDs, per-concept mastery/state, badges, and demo-profile/activity indicators:
```json
{
  "user_id": "alex",
  "total_xp": 120,
  "is_demo_profile": true,
  "has_assessment_activity": false,
  "has_peer_help_activity": false,
  "mastered_concepts": ["prob_basics"],
  "unlocked_concepts": [],
  "in_progress_concepts": ["pdf"],
  "locked_concepts": ["cdf", "expected_value", "variance"],
  "concepts": [
    { "concept_id": "prob_basics", "mastery": 0.9, "state": "mastered" },
    { "concept_id": "pdf", "mastery": 0.55, "state": "in_progress" }
  ],
  "badges": []
}
```
Mastery states and unlocks are computed by the backend using assessment-backed mastery and the canonical prerequisite graph. Seeded student personas return `is_demo_profile: true`; their initial XP/mastery are demo baselines. Activity indicators identify saved assessment and completed peer-help activity separately from that seeded baseline.

### Assessments
`GET /api/assessments?concept_id=pdf`

Response: array of question objects with `id`, `concept_id`, `question`, and `options`. Do not return `correct_index` or equivalent.

`POST /api/assessments/submit`

Request:
```json
{
  "user_id": "alex",
  "concept_id": "pdf",
  "answers": [
    { "assessment_id": 6, "selected_index": 0 },
    { "assessment_id": 7, "selected_index": 2 },
    { "assessment_id": 8, "selected_index": 1 },
    { "assessment_id": 9, "selected_index": 0 },
    { "assessment_id": 10, "selected_index": 1 }
  ]
}
```

Response:
```json
{
  "score": 0.8,
  "correct_count": 4,
  "question_count": 5,
  "previous_mastery": 0.4,
  "new_mastery": 0.8,
  "mastered": true,
  "xp_earned": 140,
  "total_xp": 260,
  "newly_unlocked_concepts": ["cdf", "expected_value"],
  "results": [
    { "assessment_id": 6, "correct": true },
    { "assessment_id": 7, "correct": true },
    { "assessment_id": 8, "correct": true },
    { "assessment_id": 9, "correct": true },
    { "assessment_id": 10, "correct": false }
  ]
}
```
This example is illustrative. The implementation specifies result-item fields in schemas and never reveals correct answers in the pre-submission endpoint. Submit one answer for each of the five questions returned for that concept. Mastery is `max(previous_assessment_backed_mastery, score)`; self-reported or unverified values are not used. Each newly correct assessment question awards 20 XP once per student/question. The first crossing of the 0.80 concept mastery threshold awards an additional 60 XP once per student/concept. Repeated or previously rewarded answers grant no additional XP. A successful peer-help completion awards 25 XP to the learner and 40 XP to the mentor once; starting a match or intervention awards no XP. All awards are recorded with unique idempotency keys in `xp_events`.

### Simulated confusion
`POST /api/demo/simulate-confusion`

Request:
```json
{ "count": 20, "document_id": "optional uploaded document ID" }
```
`count` is optional, defaults to 20, and must be between 0 and 20. Each run replaces the prior generated classroom batch, uses that many distinct hidden simulation personas, and persists ordinary confusion-event rows with `is_simulated = 1`. When `document_id` is supplied, reports use the uploaded document's dynamic learning concept and actual persisted page slide IDs in stable page order. Diagnosis uses only confirmed prerequisite edges; a document with no confirmed prerequisites produces no synthetic prerequisite gap. Replays replace prior generated rows. The personas are excluded from `/api/users`, peer matching, mentor-preference updates, and cohort mastery.

Response includes `added_events`, `simulated_students`, and the updated `pulse`. Existing seeded demo events remain in the pulse and are marked simulated.

### Clear simulated classroom confusion
`POST /api/demo/reset-simulated-confusion`

Clears only generated rows whose event keys use the `demo-sim-` namespace and whose `is_simulated` flag is set. It preserves the five seeded baseline confusion events, genuine confusion reports, student progress, uploaded documents, and all slide records.

The response contains `removed_events` and an updated `pulse` using the response shape documented under `GET /api/confusion/pulse`.

### Demo reset
`POST /api/demo/reset`

Response:
```json
{ "status": "reset" }
```
Reset restores the canonical seeded scenario.
This broader existing reset also removes generated classroom confusion events, but it resets seeded student progression. The lecturer classroom panel uses `POST /api/demo/reset-simulated-confusion` when only the simulated pulse should be cleared.

## 6. Database model guidance

SQLite tables (minimum required for MVP; agents may combine/normalize tables only with a documented reason and without changing the API):
- `users`
- `concepts`
- `concept_edges`
- `slides`
- `slide_concepts` (or equivalent if a slide can link to multiple concepts)
- `student_mastery`
- `confusion_events`
- `interventions` (optional persistence of generated intervention history)
- `assessments`
- `assessment_results` (unique per student/question for duplicate reward protection)
- `xp_events` (unique idempotency key, reason, amount and source for every award)
- `peer_help_interventions` (learner, mentor, focus concept, status, completion outcome and timestamps)
- `student_badges` (unique student/badge key and award timestamp)

Use stable IDs and foreign-key constraints where practical. Store mastery as REAL in `[0,1]` with an evidence source (`assessment` or `self_reported`); only `assessment` qualifies for peer matching or unlocks. Student rows include `mentor_opt_in` and `is_available` booleans. Keep database access and initialization centralized in `db.py`; apply additive migrations so existing Task 1–4 databases and confusion events remain intact. Keep validation models in `schemas.py` and database/record definitions in `models.py` (or clearly document the chosen representation if using raw SQLite records).

## 7. Implementation order

1. **Milestone 1 — Scaffold and data layer:** repository layout, backend configuration, SQLite initialization, schema, seed data, health endpoint, basic tests.
2. **Milestone 2 — Backend behavior and API:** graph diagnosis, retrieval and grounding, peer matching, assessment logic, routes, tests.
3. **Milestone 3 — Learner frontend:** React/Vite/Tailwind shell, typed client, slide viewer, highlighting, confusion flag, bridge UI and pulse.
4. **Milestone 4 — Skill tree and learning interactions:** Phaser 3 tree, assessment flow, mastery/XP, peer matching.
5. **Milestone 5 — Lecturer dashboard and demo polish:** anonymous dashboard, simulated confusion, reset, end-to-end verification and README.

## 8. Integration workflow

- Freeze this contract for the initial implementation.
- Backend agent implements and tests routes and response shapes before frontend integration.
- Frontend agent consumes only the documented API shapes through `frontend/src/api/client.ts`.
- Avoid both agents editing the same files at the same time.
- If agents disagree or discover a contract gap, they must stop and propose a concise change; the project owner approves and updates this document before implementation continues.
- Keep a repeatable demo and test each milestone before advancing.
