export type UserRole = "student" | "lecturer";

export type ConceptState = "locked" | "unlocked" | "in_progress" | "mastered";

export type DiagnosisType =
  | "prerequisite_gap"
  | "current_topic_support"
  | "highlighted_concept_support"
  | "no_prerequisite_gap";

export type HighlightRelationship =
  | "not_provided"
  | "unrecognized"
  | "ambiguous"
  | "unrelated"
  | "same_topic"
  | "prerequisite"
  | "mentioned_non_prerequisite";

export interface HealthResponse {
  status: string;
  llm_provider: string;
}

export interface User {
  id: string;
  name: string;
  role: UserRole;
  xp: number;
  mentor_opt_in: boolean;
  is_available: boolean;
}

export interface MentorPreferencesRequest {
  mentor_opt_in: boolean;
  is_available: boolean;
}

export interface MentorPreferencesResponse {
  user_id: string;
  mentor_opt_in: boolean;
  is_available: boolean;
}

export interface Slide {
  id: number;
  slide_number: number;
  concept_id: string;
  title: string;
  content_md: string;
  key_terms: string[];
  document_id?: string;
  document_name?: string;
  page_number?: number;
}

export interface ModuleSummary {
  id: string;
  title: string;
}

export interface DocumentMetadata {
  id: string;
  module_id: string;
  concept_id: string;
  original_filename: string;
  uploader_id: string;
  file_size: number;
  page_count: number;
  sha256: string;
  uploaded_at: string;
  learning_concept_id?: string | null;
  topic_title?: string;
  summary?: string;
  analysis_source?: "groq" | "deterministic" | "unavailable";
  analysis_diagnostics?: string;
  assessment_count?: number;
  assessment_source?: "groq" | "deterministic" | "seeded" | null;
  prerequisite_relationships?: DocumentPrerequisite[];
}

export interface DocumentPrerequisite {
  edge_id: number;
  prerequisite_document_id: string;
  prerequisite_concept_id: string;
  prerequisite_title: string;
  dependent_document_id: string;
  dependent_concept_id: string;
  dependent_title: string;
  status: "suggested" | "confirmed";
  source: "groq" | "deterministic" | "lecturer";
  evidence: string;
}

export interface UploadedSlideSummary {
  id: number;
  slide_number: number;
  page_number: number;
  concept_id: string;
  title: string;
}

export interface UploadedDocumentResponse {
  document: DocumentMetadata;
  slides: UploadedSlideSummary[];
}

export interface ReclassifiedDocumentResponse {
  document_id: string;
  slides: UploadedSlideSummary[];
}

export interface RegeneratedDocumentAnalysisResponse {
  document_id: string;
  summary: string;
  analysis_source: "groq" | "deterministic" | "unavailable";
  analysis_diagnostics: string;
  assessment_diagnostics: string;
  assessment_status: string;
  assessment_count: number;
}

export interface GraphNode {
  id: string;
  title: string;
  summary: string;
  xp_reward: number;
  tree_x: number;
  tree_y: number;
  mastery: number | null;
  state: ConceptState;
  source_type?: "seed" | "uploaded";
  document_id?: string;
  module_id?: string;
  slide_ids?: number[];
  analysis_source?: "groq" | "deterministic" | "unavailable";
}

export interface GraphEdge {
  source: string;
  target: string;
}

export interface SuggestedGraphEdge {
  edge_id: number;
  source: string;
  target: string;
  source_type: "groq" | "deterministic" | "lecturer";
  evidence: string;
}

export interface ConceptGraphResponse {
  threshold: number;
  nodes: GraphNode[];
  edges: GraphEdge[];
  suggested_edges?: SuggestedGraphEdge[];
}

export interface StudentConceptProgress {
  concept_id: string;
  mastery: number | null;
  state: ConceptState;
}

export interface StudentBadge {
  badge_id: string;
  awarded_at: string;
}

export interface StudentProgressResponse {
  user_id: string;
  total_xp: number;
  is_demo_profile: boolean;
  has_assessment_activity: boolean;
  has_peer_help_activity: boolean;
  mastered_concepts: string[];
  unlocked_concepts: string[];
  in_progress_concepts: string[];
  locked_concepts: string[];
  concepts: StudentConceptProgress[];
  badges: StudentBadge[];
}

export interface ConfusionRequest {
  user_id: string;
  slide_id?: number | null;
  concept_id?: string | null;
  highlighted_term?: string | null;
}

export interface DiagnosisResponse {
  type: DiagnosisType;
  focus_concept_id: string;
  unmet_prerequisite_ids: string[];
  topic_concept_id: string;
  recognized_highlighted_concept_id: string | null;
  investigated_concept_id: string;
  highlight_relationship: HighlightRelationship;
}

export interface CitationResponse {
  slide_id: number;
  slide_number: number;
  title: string;
  excerpt: string;
  document_name?: string | null;
  document_id?: string | null;
  page_number?: number | null;
}

export interface LearningRecommendation {
  concept_id: string | null;
  concept_name: string;
  reason: string;
  in_course_graph: boolean;
  has_lecture_material: boolean;
  slide_ids: number[];
  is_additional_material: boolean;
}

export interface InterventionResponse {
  grounded_status: "grounded" | "no_matching_material";
  explanation_md: string;
  citations: CitationResponse[];
  explanation_source: "lecture_grounded" | "additional_ai" | "unavailable";
  learning_recommendations: LearningRecommendation[];
}

export interface ConfusionResponse {
  event_id: number;
  diagnosis: DiagnosisResponse;
  intervention: InterventionResponse;
}

export interface SlidePulseCount {
  slide_id: number;
  count: number;
}

export interface ConceptPulseCount {
  concept_id: string;
  count: number;
}

export interface ConfusionPulseResponse {
  total_events: number;
  simulated_event_count: number;
  genuine_event_count: number;
  by_slide: Array<SlidePulseCount & { simulated_count: number; genuine_count: number }>;
  by_concept: Array<ConceptPulseCount & { simulated_count: number; genuine_count: number }>;
}

export interface DashboardSlideItem {
  slide_id: number;
  slide_number: number;
  title: string;
  concept_id: string;
  count: number;
  simulated_count: number;
  genuine_count: number;
  prerequisite_gap_count: number;
  direct_confusion_count: number;
}

export interface DashboardConceptItem {
  concept_id: string;
  title: string;
  total_count: number;
  prerequisite_gap_count: number;
  current_topic_count: number;
  direct_confusion_count: number;
  highlighted_concept_support_count: number;
  simulated_count: number;
  genuine_count: number;
  prerequisite_gap_student_count: number;
  direct_confusion_student_count: number;
}

export interface DashboardTopTerm {
  term: string;
  count: number;
}

export interface DashboardCohortMasteryItem {
  concept_id: string;
  title: string;
  avg_mastery: number;
  mastered_count: number;
}

export interface DashboardSummaryResponse {
  total_events: number;
  simulated_event_count: number;
  genuine_event_count: number;
  by_slide: DashboardSlideItem[];
  by_concept: DashboardConceptItem[];
  top_terms: DashboardTopTerm[];
  cohort_mastery: DashboardCohortMasteryItem[];
}

export interface PeerMatchDiagnosis {
  type: DiagnosisType;
  focus_concept_id: string;
  topic_concept_id?: string;
  recognized_highlighted_concept_id?: string | null;
  investigated_concept_id?: string;
  highlight_relationship?: HighlightRelationship;
}

export interface PeerMatchItem {
  user_id: string;
  name: string;
  xp: number;
  mastery_by_concept: Record<string, number>;
  reason: string;
  current_mentoring_load: number;
  mentoring_capacity: number;
}

export interface PeerMatchResponse {
  diagnosis: PeerMatchDiagnosis;
  required_concepts: string[];
  matches: PeerMatchItem[];
}

export interface PeerHelpRequest {
  user_id: string;
  mentor_id: string;
  concept_id: string;
  slide_id?: number | null;
  highlighted_term?: string | null;
}

export interface PeerHelpStartResponse {
  intervention_id: number;
  status: string;
  mentor_id: string;
  focus_concept_id: string;
}

export interface PeerHelpCompleteResponse {
  intervention_id: number;
  status: string;
  successful: boolean;
  learner_xp_earned: number;
  mentor_xp_earned: number;
  mentor_badge_awarded: boolean;
}

export interface AssessmentQuestion {
  id: number;
  concept_id: string;
  question: string;
  options: string[];
}

export interface AssessmentAnswer {
  assessment_id: number;
  selected_index: number;
}

export interface AssessmentSubmission {
  user_id: string;
  concept_id: string;
  answers: AssessmentAnswer[];
}

export interface AssessmentResultItem {
  assessment_id: number;
  correct: boolean;
}

export interface AssessmentSubmitResponse {
  score: number;
  correct_count: number;
  question_count: number;
  previous_mastery: number;
  new_mastery: number;
  mastered: boolean;
  xp_earned: number;
  total_xp: number;
  newly_unlocked_concepts: string[];
  results: AssessmentResultItem[];
}

export interface SimulateConfusionResponse {
  added_events: number;
  simulated_students: number;
  document_id?: string | null;
  pulse: ConfusionPulseResponse;
}

export interface ResetSimulatedConfusionResponse {
  removed_events: number;
  pulse: ConfusionPulseResponse;
}

export interface ResetDemoResponse {
  status: string;
}
