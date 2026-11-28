import { CheckCircle2, Save, UsersRound } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { useAppContext } from "../../state/AppContext";

export function MentorPreferencesCard() {
  const { selectedUser, updateMentorPreferences } = useAppContext();
  const [mentorOptIn, setMentorOptIn] = useState(false);
  const [isAvailable, setIsAvailable] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [feedback, setFeedback] = useState<
    { kind: "success" | "error"; message: string } | null
  >(null);

  useEffect(() => {
    if (selectedUser?.role !== "student") return;
    setMentorOptIn(selectedUser.mentor_opt_in);
    setIsAvailable(selectedUser.is_available);
    setFeedback(null);
  }, [selectedUser?.id]);

  if (selectedUser?.role !== "student") return null;
  const student = selectedUser;

  const hasChanges =
    mentorOptIn !== student.mentor_opt_in ||
    isAvailable !== student.is_available;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSaving(true);
    setFeedback(null);
    try {
      await updateMentorPreferences(student.id, {
        mentor_opt_in: mentorOptIn,
        is_available: isAvailable,
      });
      setFeedback({ kind: "success", message: "Mentor preferences saved." });
    } catch (error) {
      setFeedback({
        kind: "error",
        message:
          error instanceof Error ? error.message : "Could not save preferences.",
      });
    } finally {
      setIsSaving(false);
    }
  }

  function updateDraft(setter: (value: boolean) => void, value: boolean) {
    setter(value);
    setFeedback(null);
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
      <div className="flex items-start gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-violet-50 text-violet-700">
          <UsersRound aria-hidden="true" className="h-5 w-5" />
        </div>
        <div>
          <h2 className="text-base font-semibold text-slate-900">Peer mentoring</h2>
          <p className="mt-1 text-sm leading-5 text-slate-600">
            Choose whether classmates can find you for prerequisite support.
          </p>
        </div>
      </div>

      <form className="mt-5 space-y-4" onSubmit={handleSubmit}>
        <label className="flex cursor-pointer items-center justify-between gap-4 rounded-xl border border-slate-200 px-4 py-3 transition-colors hover:border-violet-200 hover:bg-violet-50/40">
          <span>
            <span className="block text-sm font-medium text-slate-800">Opt in to mentoring</span>
            <span className="mt-0.5 block text-xs text-slate-500">
              Allow eligible students to see you as a mentor.
            </span>
          </span>
          <input
            aria-label="Opt in to mentoring"
            checked={mentorOptIn}
            className="h-5 w-5 shrink-0 accent-violet-600 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-600"
            disabled={isSaving}
            onChange={(event) => updateDraft(setMentorOptIn, event.target.checked)}
            type="checkbox"
          />
        </label>

        <label className="flex cursor-pointer items-center justify-between gap-4 rounded-xl border border-slate-200 px-4 py-3 transition-colors hover:border-violet-200 hover:bg-violet-50/40">
          <span>
            <span className="block text-sm font-medium text-slate-800">Available for peer support</span>
            <span className="mt-0.5 block text-xs text-slate-500">
              Pause new suggestions when you are busy.
            </span>
          </span>
          <input
            aria-label="Available for peer support"
            checked={isAvailable}
            className="h-5 w-5 shrink-0 accent-violet-600 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-600"
            disabled={isSaving}
            onChange={(event) => updateDraft(setIsAvailable, event.target.checked)}
            type="checkbox"
          />
        </label>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <div aria-live="polite" className="min-h-5 text-sm">
            {feedback && (
              <span
                className={
                  feedback.kind === "success" ? "text-emerald-700" : "text-rose-700"
                }
              >
                {feedback.kind === "success" && (
                  <CheckCircle2 aria-hidden="true" className="mr-1.5 inline h-4 w-4 align-[-3px]" />
                )}
                {feedback.message}
              </span>
            )}
          </div>
          <button
            className="inline-flex items-center gap-2 rounded-lg bg-violet-700 px-3.5 py-2 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-violet-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-700 disabled:cursor-not-allowed disabled:bg-slate-300"
            disabled={!hasChanges || isSaving}
            type="submit"
          >
            <Save aria-hidden="true" className="h-4 w-4" />
            {isSaving ? "Saving…" : "Save preferences"}
          </button>
        </div>
      </form>
    </section>
  );
}
