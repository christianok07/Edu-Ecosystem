import { AlertCircle, CheckCircle2, LoaderCircle, Sparkles } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { apiClient, ApiError } from "../../api/client";
import type {
  AssessmentQuestion,
  AssessmentSubmitResponse,
  GraphNode,
} from "../../types/api";

function errorText(error: unknown): string {
  if (error instanceof ApiError) return error.detail;
  return error instanceof Error ? error.message : "The assessment could not be loaded.";
}

export function AssessmentPanel({
  studentId,
  concept,
  graphNodes,
  onProgressUpdated,
}: {
  studentId: string;
  concept: GraphNode;
  graphNodes: GraphNode[];
  onProgressUpdated: () => Promise<void>;
}) {
  const [questions, setQuestions] = useState<AssessmentQuestion[]>([]);
  const [answers, setAnswers] = useState<Record<number, number>>({});
  const [result, setResult] = useState<AssessmentSubmitResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    apiClient.getAssessments(concept.id)
      .then((items) => {
        if (active) setQuestions(items);
      })
      .catch((reason: unknown) => {
        if (active) setError(errorText(reason));
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => { active = false; };
  }, [concept.id]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!studentId || questions.length === 0 || questions.some((question) => answers[question.id] === undefined)) return;
    setError(null);
    setIsSubmitting(true);
    let submission;
    try {
      submission = await apiClient.submitAssessment({
        user_id: studentId,
        concept_id: concept.id,
        answers: questions.map((question) => ({
          assessment_id: question.id,
          selected_index: answers[question.id],
        })),
      });
    } catch (reason) {
      setError(errorText(reason));
      setIsSubmitting(false);
      return;
    }
    setIsSubmitting(false);
    setResult(submission);
    try {
      await onProgressUpdated();
    } catch (reason) {
      setError(`Assessment saved, but progress could not refresh: ${errorText(reason)}`);
    }
  }

  const resultById = new Map(result?.results.map((item) => [item.assessment_id, item.correct]) ?? []);

  return (
    <section aria-labelledby="assessment-title" className="rounded-2xl border border-indigo-100 bg-white p-5 shadow-sm sm:p-6">
      <div className="flex items-start gap-3">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700">
          <CheckCircle2 aria-hidden="true" className="h-5 w-5" />
        </span>
        <div>
          <h3 id="assessment-title" className="font-semibold text-slate-900">{concept.title} assessment</h3>
          <p className="mt-1 text-sm text-slate-600">Your submitted answers update backend mastery and can earn XP once per correct question.</p>
        </div>
      </div>

      {isLoading ? (
        <p className="mt-5 flex items-center gap-2 text-sm text-slate-500"><LoaderCircle className="h-4 w-4 animate-spin" />Loading assessment…</p>
      ) : error && questions.length === 0 ? (
        <p role="alert" className="mt-4 flex gap-2 rounded-xl bg-rose-50 p-3 text-sm text-rose-800"><AlertCircle className="h-4 w-4 shrink-0" />{error}</p>
      ) : questions.length === 0 ? (
        <p className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm leading-5 text-amber-900">
          {concept.source_type === "uploaded"
            ? "Assessment unavailable: the extracted lecture text did not support a reliable, grounded quiz. No mastery or XP can be earned for this document yet."
            : "No assessment questions are available for this concept."}
        </p>
      ) : (
        <form onSubmit={(event) => void submit(event)} className="mt-5 space-y-5">
          {questions.map((question, index) => (
            <fieldset key={question.id} className="rounded-xl border border-slate-200 p-4">
              <legend className="px-1 text-sm font-semibold text-slate-800">{index + 1}. {question.question}</legend>
              <div className="mt-2 space-y-2">
                {question.options.map((option, optionIndex) => {
                  const wasCorrect = resultById.get(question.id);
                  const wasAnswered = result !== null && wasCorrect !== undefined;
                  return (
                    <label key={`${question.id}-${optionIndex}`} className={`flex cursor-pointer items-start gap-2 rounded-lg p-2 text-sm transition ${answers[question.id] === optionIndex ? "bg-indigo-50 text-indigo-900" : "hover:bg-slate-50"}`}>
                      <input
                        type="radio"
                        name={`assessment-${question.id}`}
                        value={optionIndex}
                        checked={answers[question.id] === optionIndex}
                        onChange={() => {
                          setAnswers((current) => ({ ...current, [question.id]: optionIndex }));
                          setError(null);
                        }}
                        className="mt-0.5 accent-indigo-600"
                      />
                      <span className="flex-1">{option}</span>
                      {wasAnswered && answers[question.id] === optionIndex && (
                        <span className={`text-xs font-semibold ${wasCorrect ? "text-emerald-700" : "text-amber-700"}`}>
                          {wasCorrect ? "Correct" : "Review"}
                        </span>
                      )}
                    </label>
                  );
                })}
              </div>
            </fieldset>
          ))}
          {error && <p role="alert" className="flex gap-2 rounded-xl bg-rose-50 p-3 text-sm text-rose-800"><AlertCircle className="h-4 w-4 shrink-0" />{error}</p>}
          <button
            type="submit"
            disabled={isSubmitting || questions.length === 0 || questions.some((question) => answers[question.id] === undefined)}
            className="inline-flex min-h-10 items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            {isSubmitting && <LoaderCircle aria-hidden="true" className="h-4 w-4 animate-spin" />}
            {isSubmitting ? "Submitting…" : "Submit assessment"}
          </button>
        </form>
      )}

      {result && (
        <div role="status" className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-4">
          <p className="font-semibold text-emerald-900">Assessment recorded: {result.correct_count}/{result.question_count} correct ({Math.round(result.score * 100)}%)</p>
          <p className="mt-1 inline-flex items-center gap-1.5 text-sm text-emerald-800">
            <Sparkles aria-hidden="true" className="h-4 w-4" />+{result.xp_earned} XP · total {result.total_xp} XP
          </p>
          {result.newly_unlocked_concepts.length > 0 && (
            <p className="mt-2 text-sm text-emerald-800">
              Progress opened for: {result.newly_unlocked_concepts.map((id) => graphNodes.find((node) => node.id === id)?.title ?? id).join(", ")}.
            </p>
          )}
        </div>
      )}
    </section>
  );
}
