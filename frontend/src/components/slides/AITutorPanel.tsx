import {
  AlertCircle,
  BookOpenCheck,
  CheckCircle2,
  CircleHelp,
  FileText,
  GraduationCap,
  Sparkles,
} from "lucide-react";
import { Link } from "react-router-dom";
import { SlideMarkdown } from "./SlideMarkdown";
import type { ConfusionResponse, DiagnosisResponse } from "../../types/api";

interface AITutorPanelProps {
  result: ConfusionResponse | null;
  loading: boolean;
  error: string | null;
  conceptTitleById: ReadonlyMap<string, string>;
  onRetry: () => void;
}

function conceptTitle(conceptId: string, titles: ReadonlyMap<string, string>): string {
  return titles.get(conceptId) ?? conceptId.replaceAll("_", " ");
}

function diagnosisMessage(
  diagnosis: DiagnosisResponse,
  titles: ReadonlyMap<string, string>
): string {
  const focus = conceptTitle(diagnosis.focus_concept_id, titles);
  const topic = conceptTitle(diagnosis.topic_concept_id, titles);
  const investigated = conceptTitle(diagnosis.investigated_concept_id, titles);

  if (diagnosis.type === "prerequisite_gap") {
    return `You may need to review ${focus} before continuing with ${investigated}.`;
  }
  if (diagnosis.type === "highlighted_concept_support") {
    return `Your assessed prerequisites are in place. You may need more practice with ${investigated}.`;
  }
  if (diagnosis.type === "current_topic_support") {
    return `Your assessed prerequisites are in place. You may need more practice with ${topic}.`;
  }
  return `Your assessed prerequisites and ${topic} are at the mastery threshold. If this still feels unclear, focus on the explanation and examples below.`;
}

function sourceLabel(source: ConfusionResponse["intervention"]["explanation_source"]): string {
  if (source === "lecture_grounded") return "Lecture-grounded explanation";
  if (source === "additional_ai") return "Additional AI material · outside lecture notes";
  return "Explanation unavailable";
}

export function AITutorPanel({
  result,
  loading,
  error,
  conceptTitleById,
  onRetry,
}: AITutorPanelProps) {
  const intervention = result?.intervention;
  const diagnosis = result?.diagnosis;

  return (
    <section
      aria-busy={loading}
      aria-live="polite"
      className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm"
      id="ai-tutor-panel"
    >
      <div className="border-b border-slate-100 bg-gradient-to-r from-indigo-50 via-white to-violet-50 px-5 py-4">
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-700 text-white shadow-sm shadow-indigo-900/15">
            <Sparkles aria-hidden="true" className="h-5 w-5" />
          </span>
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.12em] text-indigo-700">Learning support</p>
            <h2 className="mt-0.5 text-base font-semibold text-slate-950">AI Tutor</h2>
          </div>
        </div>
      </div>

      <div className="flex flex-col gap-5 p-5">
        {loading && (
          <div className="flex items-center gap-3 rounded-xl bg-indigo-50 px-4 py-4 text-sm font-medium text-indigo-900">
            <span className="h-5 w-5 animate-spin rounded-full border-2 border-indigo-200 border-t-indigo-700" />
            Preparing help for this selection…
          </div>
        )}

        {error && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 p-4" role="alert">
            <div className="flex items-start gap-2.5">
              <AlertCircle aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-rose-700" />
              <div>
                <p className="text-sm font-semibold text-rose-900">The tutor could not respond</p>
                <p className="mt-1 text-sm leading-5 text-rose-800">{error}</p>
                <button
                  className="mt-3 rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-xs font-semibold text-rose-900 transition-colors hover:bg-rose-100"
                  onClick={onRetry}
                  type="button"
                >
                  Try again
                </button>
              </div>
            </div>
          </div>
        )}

        {!loading && !error && !result && (
          <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50/70 px-4 py-5 text-center">
            <CircleHelp aria-hidden="true" className="mx-auto h-6 w-6 text-slate-400" />
            <p className="mt-2 text-sm font-semibold text-slate-800">Choose a term to get help</p>
            <p className="mt-1 text-xs leading-5 text-slate-500">
              The tutor will use your assessed knowledge and the supplied lecture material.
            </p>
          </div>
        )}

        {result && diagnosis && intervention && (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <span className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold ${
                intervention.explanation_source === "lecture_grounded"
                  ? "bg-emerald-50 text-emerald-800 ring-1 ring-inset ring-emerald-200"
                  : intervention.explanation_source === "additional_ai"
                    ? "bg-violet-50 text-violet-800 ring-1 ring-inset ring-violet-200"
                    : "bg-slate-100 text-slate-700 ring-1 ring-inset ring-slate-200"
              }`}>
                {intervention.explanation_source === "lecture_grounded" ? (
                  <CheckCircle2 aria-hidden="true" className="h-3.5 w-3.5" />
                ) : intervention.explanation_source === "additional_ai" ? (
                  <Sparkles aria-hidden="true" className="h-3.5 w-3.5" />
                ) : (
                  <AlertCircle aria-hidden="true" className="h-3.5 w-3.5" />
                )}
                {sourceLabel(intervention.explanation_source)}
              </span>
            </div>

            <div className="order-2 rounded-xl border border-amber-200 bg-amber-50/80 p-4">
              <div className="flex items-start gap-2.5">
                <GraduationCap aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-amber-800" />
                <div>
                  <h3 className="text-xs font-bold uppercase tracking-wide text-amber-950">Your learning path</h3>
                  <p className="mt-1.5 text-sm leading-6 text-amber-950">
                    {diagnosisMessage(diagnosis, conceptTitleById)}
                  </p>
                  {diagnosis.highlight_relationship === "mentioned_non_prerequisite" &&
                    diagnosis.recognized_highlighted_concept_id && (
                      <p className="mt-2 border-t border-amber-200 pt-2 text-xs leading-5 text-amber-900">
                        {conceptTitle(diagnosis.recognized_highlighted_concept_id, conceptTitleById)} is mentioned here, but it is not an official prerequisite of {conceptTitle(diagnosis.topic_concept_id, conceptTitleById)}.
                      </p>
                    )}
                  {diagnosis.highlight_relationship === "prerequisite" &&
                    diagnosis.recognized_highlighted_concept_id && (
                      <p className="mt-2 border-t border-amber-200 pt-2 text-xs leading-5 text-amber-900">
                        The backend identifies {conceptTitle(diagnosis.recognized_highlighted_concept_id, conceptTitleById)} as a prerequisite of {conceptTitle(diagnosis.topic_concept_id, conceptTitleById)}.
                      </p>
                    )}
                </div>
              </div>
            </div>

            <section aria-labelledby="tutor-explanation-title" className="order-1">
              <div className="mb-2 flex items-center gap-2">
                <BookOpenCheck aria-hidden="true" className="h-4 w-4 text-indigo-700" />
                <h3 className="text-sm font-semibold text-slate-900" id="tutor-explanation-title">Explanation</h3>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white px-4 py-3">
                <SlideMarkdown content={intervention.explanation_md} />
              </div>
            </section>

            {intervention.explanation_source === "lecture_grounded" && (
              <section aria-labelledby="tutor-citations-title" className="order-3">
                <div className="mb-2 flex items-center gap-2">
                  <FileText aria-hidden="true" className="h-4 w-4 text-emerald-700" />
                  <h3 className="text-sm font-semibold text-slate-900" id="tutor-citations-title">Verified lecture sources</h3>
                </div>
                {intervention.citations.length > 0 ? (
                  <ol className="space-y-2">
                    {intervention.citations.map((citation) => (
                      <li className="rounded-xl border border-emerald-100 bg-emerald-50/50 p-3" key={`${citation.slide_id}-${citation.slide_number}`}>
                        <Link
                          className="text-xs font-semibold text-emerald-900 underline decoration-emerald-300 underline-offset-2 hover:text-emerald-700"
                          to={`/slides/${citation.slide_id}`}
                        >
                          {citation.document_name && citation.page_number != null
                            ? `${citation.document_name} · PDF page ${citation.page_number}`
                            : `Slide ${citation.slide_number}: ${citation.title}`}
                        </Link>
                        <p className="mt-1.5 whitespace-pre-line text-xs leading-5 text-slate-700">{citation.excerpt}</p>
                      </li>
                    ))}
                  </ol>
                ) : (
                  <p className="rounded-xl bg-slate-50 p-3 text-xs leading-5 text-slate-600">
                    The backend did not return a verified slide citation for this explanation.
                  </p>
                )}
              </section>
            )}

            {intervention.explanation_source === "additional_ai" && (
              <p className="order-3 rounded-xl border border-violet-200 bg-violet-50 px-3.5 py-3 text-xs leading-5 text-violet-900">
                This is supplemental AI material outside the lecture notes. It has no lecture citations.
              </p>
            )}

            <section aria-labelledby="tutor-recommendations-title" className="order-4">
              <div className="mb-2 flex items-center gap-2">
                <BookOpenCheck aria-hidden="true" className="h-4 w-4 text-indigo-700" />
                <h3 className="text-sm font-semibold text-slate-900" id="tutor-recommendations-title">Recommended next steps</h3>
              </div>
              {intervention.learning_recommendations.length > 0 ? (
                <ul className="space-y-2">
                  {intervention.learning_recommendations.map((recommendation, index) => {
                    const isUnmetPrerequisite = diagnosis.unmet_prerequisite_ids.includes(
                      recommendation.concept_id ?? ""
                    );
                    const relationshipTarget = conceptTitle(
                      diagnosis.investigated_concept_id,
                      conceptTitleById
                    );
                    const diagnosisIsInvestigatingHighlight =
                      diagnosis.investigated_concept_id !== diagnosis.topic_concept_id;
                    const badge = recommendation.is_additional_material || !recommendation.in_course_graph
                      ? "Additional learning material"
                      : isUnmetPrerequisite
                        ? "Course prerequisite"
                        : "Course concept";
                    return (
                      <li className="rounded-xl border border-slate-200 bg-slate-50/80 p-3" key={`${recommendation.concept_id ?? recommendation.concept_name}-${index}`}>
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-sm font-semibold text-slate-900">{recommendation.concept_name}</span>
                          <span className={`rounded-full px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide ${badge === "Additional learning material" ? "bg-violet-100 text-violet-800" : badge === "Course prerequisite" ? "bg-amber-100 text-amber-900" : "bg-indigo-100 text-indigo-800"}`}>
                            {badge}
                          </span>
                        </div>
                        <p className="mt-1.5 text-xs leading-5 text-slate-600">{recommendation.reason}</p>
                        {isUnmetPrerequisite && (
                          <p className="mt-1 text-[11px] leading-5 text-slate-500">
                            Prerequisite support for {relationshipTarget}.
                            {diagnosis.highlight_relationship === "mentioned_non_prerequisite" &&
                              diagnosisIsInvestigatingHighlight &&
                              ` The diagnosis focuses on the highlighted concept; separately, the backend says that highlight is not an official prerequisite of ${conceptTitle(diagnosis.topic_concept_id, conceptTitleById)}.`}
                            {diagnosis.highlight_relationship === "mentioned_non_prerequisite" &&
                              !diagnosisIsInvestigatingHighlight &&
                              ` The highlighted concept is mentioned on the slide, but it is not an official prerequisite of ${conceptTitle(diagnosis.topic_concept_id, conceptTitleById)}.`}
                          </p>
                        )}
                        {recommendation.slide_ids.length > 0 && (
                          <div className="mt-2 flex flex-wrap gap-2">
                            {recommendation.slide_ids.map((id) => (
                              <Link
                                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-indigo-700 transition-colors hover:border-indigo-200 hover:bg-indigo-50"
                                to={`/slides/${id}`}
                                key={id}
                              >
                                <FileText aria-hidden="true" className="h-3.5 w-3.5" /> Study slide {id}
                              </Link>
                            ))}
                          </div>
                        )}
                        {recommendation.has_lecture_material && recommendation.slide_ids.length === 0 && (
                          <p className="mt-2 text-[11px] text-slate-500">Lecture material is available, but no slide reference was returned.</p>
                        )}
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <p className="rounded-xl bg-slate-50 p-3 text-xs leading-5 text-slate-600">
                  No additional course recommendations were returned for this request.
                </p>
              )}
            </section>
          </>
        )}
      </div>
    </section>
  );
}
