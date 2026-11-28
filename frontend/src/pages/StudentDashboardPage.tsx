import { Award, CheckCircle2, Lock, Sparkles, Unlock } from "lucide-react";
import { useAppContext } from "../state/AppContext";

export function StudentDashboardPage() {
  const { selectedUser, studentProgress, isProgressLoading } = useAppContext();

  if (!selectedUser) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-600">
        Loading demo student profile...
      </div>
    );
  }

  if (selectedUser.role !== "student") {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-6">
        <h1 className="text-lg font-semibold text-slate-900">
          Student Dashboard
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Currently viewing as <strong>{selectedUser.name}</strong> (lecturer).
          Select a student persona in the header to view student XP and
          progression.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Welcome back, {selectedUser.name}
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Student learning dashboard · Probability &amp; Statistics module
          </p>
        </div>
        <div className="inline-flex items-center gap-2 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-2 text-sm font-semibold text-indigo-700 tabular-nums">
          <Sparkles className="h-4 w-4" />
          {isProgressLoading || !studentProgress
            ? "Loading XP..."
            : `${studentProgress.total_xp} Total XP`}
        </div>
      </div>

      {/* Live backend progress summary */}
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-emerald-200 bg-white p-5">
          <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wide text-emerald-700">
            <span>Mastered Concepts</span>
            <CheckCircle2 className="h-4 w-4" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-slate-900 tabular-nums">
            {studentProgress ? studentProgress.mastered_concepts.length : "—"}
          </p>
        </div>

        <div className="rounded-2xl border border-indigo-200 bg-white p-5">
          <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wide text-indigo-700">
            <span>Unlocked Concepts</span>
            <Unlock className="h-4 w-4" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-slate-900 tabular-nums">
            {studentProgress ? studentProgress.unlocked_concepts.length : "—"}
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between text-xs font-medium uppercase tracking-wide text-slate-500">
            <span>Locked Concepts</span>
            <Lock className="h-4 w-4" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-slate-900 tabular-nums">
            {studentProgress ? studentProgress.locked_concepts.length : "—"}
          </p>
        </div>
      </div>

      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-6">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-800">
          <Award className="h-4 w-4 text-indigo-600" />
          <span>Phase 1 Route Placeholder — Student Dashboard</span>
        </div>
        <p className="mt-1.5 text-sm text-slate-600">
          Connected to <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">/api/students/{selectedUser.id}/progress</code>.
          Concept progress cards, mentor preferences, and assessment launchers
          will be added in Phases 2–3.
        </p>
      </div>
    </div>
  );
}
