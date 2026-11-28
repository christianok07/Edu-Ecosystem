import { BookOpen } from "lucide-react";
import { useAppContext } from "../state/AppContext";

export function SlideStudyPage() {
  const { selectedUser } = useAppContext();

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Lecture Slides
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Active persona: {selectedUser?.name ?? "Loading..."}
        </p>
      </div>

      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-6">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-800">
          <BookOpen className="h-4 w-4 text-indigo-600" />
          <span>Phase 1 Route Placeholder — Lecture Slide Viewer</span>
        </div>
        <p className="mt-1.5 text-sm text-slate-600">
          The interactive Probability &amp; Statistics slide viewer, term
          highlighting, confusion diagnosis, grounded bridge explanations, and
          peer mentor matching will be implemented in Phases 2–3.
        </p>
      </div>
    </div>
  );
}
