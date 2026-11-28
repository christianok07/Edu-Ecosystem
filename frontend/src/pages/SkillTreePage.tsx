import { GitBranch } from "lucide-react";
import { useAppContext } from "../state/AppContext";

export function SkillTreePage() {
  const { selectedUser } = useAppContext();

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          2D Knowledge Skill Tree
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Active persona: {selectedUser?.name ?? "Loading..."}
        </p>
      </div>

      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-6">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-800">
          <GitBranch className="h-4 w-4 text-indigo-600" />
          <span>Phase 1 Route Placeholder — Phaser 3 Skill Tree</span>
        </div>
        <p className="mt-1.5 text-sm text-slate-600">
          The interactive Phaser 3 concept dependency graph (Probability Basics,
          PDF, CDF, Expected Value, Variance) and node inspector will be
          implemented in Phase 4.
        </p>
      </div>
    </div>
  );
}
