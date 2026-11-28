import { BarChart3 } from "lucide-react";
import { useAppContext } from "../state/AppContext";

export function LecturerDashboardPage() {
  const { selectedUser } = useAppContext();

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Lecturer Confusion Dashboard
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Active persona: {selectedUser?.name ?? "Loading..."} (
          {selectedUser?.role ?? "—"})
        </p>
      </div>

      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-6">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-800">
          <BarChart3 className="h-4 w-4 text-indigo-600" />
          <span>Phase 1 Route Placeholder — Lecturer Analytics</span>
        </div>
        <p className="mt-1.5 text-sm text-slate-600">
          Aggregate confusion hotspots, prerequisite-gap vs. current-topic
          breakdowns, cohort mastery charts, top highlighted terms, and demo
          simulation/reset controls will be implemented in Phase 5.
        </p>
      </div>
    </div>
  );
}
