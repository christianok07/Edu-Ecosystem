import {
  Award,
  BookOpen,
  CheckCircle2,
  Clock3,
  LockKeyhole,
  Sparkles,
  UnlockKeyhole,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AssessmentPanel } from "../components/skilltree/AssessmentPanel";
import { PeerMentorPanel } from "../components/skilltree/PeerMentorPanel";
import { SkillTreeCanvas } from "../game/SkillTreeCanvas";
import { useAppContext } from "../state/AppContext";
import type { ConceptState, GraphNode, SuggestedGraphEdge } from "../types/api";

const STATE_STYLE: Record<ConceptState, { label: string; badge: string; icon: typeof CheckCircle2 }> = {
  mastered: { label: "Mastered", badge: "bg-emerald-50 text-emerald-800 border-emerald-200", icon: CheckCircle2 },
  in_progress: { label: "In progress", badge: "bg-sky-50 text-sky-800 border-sky-200", icon: Clock3 },
  unlocked: { label: "Available", badge: "bg-indigo-50 text-indigo-800 border-indigo-200", icon: UnlockKeyhole },
  locked: { label: "Locked", badge: "bg-slate-100 text-slate-600 border-slate-200", icon: LockKeyhole },
};

export function SkillTreePage() {
  const {
    selectedUser,
    studentProgress,
    conceptGraph,
    isProgressLoading,
    refreshStudentProgress,
  } = useAppContext();
  const [searchParams] = useSearchParams();
  const requestedConcept = searchParams.get("concept_id");
  const [selectedConceptId, setSelectedConceptId] = useState<string | null>(null);

  useEffect(() => {
    if (!conceptGraph?.nodes.length) return;
    setSelectedConceptId((current) => {
      if (current && conceptGraph.nodes.some((node) => node.id === current)) return current;
      if (requestedConcept && conceptGraph.nodes.some((node) => node.id === requestedConcept)) return requestedConcept;
      return conceptGraph.nodes.find((node) => node.state === "in_progress")?.id
        ?? conceptGraph.nodes.find((node) => node.state === "unlocked")?.id
        ?? conceptGraph.nodes[0].id;
    });
  }, [conceptGraph, requestedConcept]);

  const selectedNode = conceptGraph?.nodes.find((node) => node.id === selectedConceptId) ?? null;
  const prerequisites = conceptGraph?.edges
    .filter((edge) => edge.target === selectedNode?.id)
    .map((edge) => conceptGraph.nodes.find((node) => node.id === edge.source))
    .filter((node): node is GraphNode => node !== undefined) ?? [];
  const suggestedPrerequisites = conceptGraph?.suggested_edges
    ?.filter((edge) => edge.target === selectedNode?.id)
    .map((edge) => ({ edge, node: conceptGraph.nodes.find((node) => node.id === edge.source) }))
    .filter((item): item is { edge: SuggestedGraphEdge; node: GraphNode } => item.node !== undefined) ?? [];
  if (!selectedUser || selectedUser.role !== "student") {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h1 className="text-lg font-semibold text-slate-900">Student skill tree</h1>
        <p className="mt-1 text-sm leading-6 text-slate-600">Select a student persona to see assessment-backed mastery and progression.</p>
      </div>
    );
  }

  if (isProgressLoading || !conceptGraph || !studentProgress || studentProgress.user_id !== selectedUser.id) {
    return <div className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-600">Loading your skill tree…</div>;
  }

  const state = selectedNode ? STATE_STYLE[selectedNode.state] : null;
  const StateIcon = state?.icon;
  const masteryPercent = selectedNode?.mastery === null || selectedNode?.mastery === undefined
    ? null
    : Math.round(selectedNode.mastery * 100);
  const notMasteredPrerequisites = prerequisites.filter((node) => node.state !== "mastered");

  function unlockGuidance(node: GraphNode): string {
    if (node.state === "mastered") return "This concept has reached the 80% mastery threshold.";
    if (node.state === "locked") {
      return notMasteredPrerequisites.length
        ? `Master ${notMasteredPrerequisites.map((item) => item.title).join(" and ")} to at least 80% before this concept unlocks.`
        : "Required prerequisite mastery is not yet demonstrated.";
    }
    if (node.state === "in_progress") return `Prerequisites are mastered. Reach 80% assessment mastery to complete this concept.`;
    return prerequisites.length
      ? "Prerequisites are mastered. Complete an assessment to begin building mastery."
      : node.source_type === "uploaded"
        ? "No prerequisites are confirmed for this document. Complete its assessment to build mastery."
        : "Foundational concept. Complete an assessment to build mastery.";
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-semibold text-indigo-700">Learning progression</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950 sm:text-3xl">2D Concept Skill Tree</h1>
          <p className="mt-2 text-sm text-slate-600">{selectedUser.name} · Probability and Statistics</p>
        </div>
        <div className="flex items-center gap-3 self-start rounded-xl border border-indigo-100 bg-white px-4 py-3 shadow-sm sm:self-auto">
          <Sparkles aria-hidden="true" className="h-5 w-5 text-amber-500" />
          <div><p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Saved XP</p><p className="font-semibold tabular-nums text-slate-900">{studentProgress.total_xp} XP</p></div>
        </div>
      </header>

      {studentProgress.is_demo_profile && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm leading-5 text-amber-950">
          <strong>Seeded demo profile.</strong> Starting mastery and XP include demo values.
          {studentProgress.has_assessment_activity || studentProgress.has_peer_help_activity
            ? " Saved assessment and peer-help activity is reflected alongside that baseline."
            : " New assessment and completed peer-help activity will be saved to this demo profile."}
        </div>
      )}

      <section aria-label="Skill tree status legend" className="flex flex-wrap gap-2">
        {(Object.entries(STATE_STYLE) as [ConceptState, (typeof STATE_STYLE)[ConceptState]][]).map(([key, value]) => {
          const Icon = value.icon;
          return <span key={key} className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold ${value.badge}`}><Icon aria-hidden="true" className="h-3.5 w-3.5" />{value.label}</span>;
        })}
        <span className="inline-flex items-center rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-600">Lines point prerequisite → dependent concept</span>
      </section>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.55fr)_minmax(320px,0.85fr)]">
        <section aria-label="Interactive prerequisite graph" className="min-w-0 rounded-2xl border border-slate-200 bg-white p-3 shadow-sm sm:p-5">
          <SkillTreeCanvas
            graph={conceptGraph}
            onSelectConcept={setSelectedConceptId}
            selectedConceptId={selectedConceptId}
          />
          <div className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {conceptGraph.nodes.map((node) => {
              const NodeIcon = STATE_STYLE[node.state].icon;
              return (
                <button
                  key={node.id}
                  type="button"
                  aria-pressed={selectedNode?.id === node.id}
                  onClick={() => setSelectedConceptId(node.id)}
                  className={`flex min-h-11 items-center justify-between gap-2 rounded-xl border px-3 py-2 text-left text-xs font-semibold transition ${selectedNode?.id === node.id ? "border-indigo-300 bg-indigo-50 text-indigo-900 ring-1 ring-indigo-200" : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"}`}
                >
                  <span className="truncate">{node.title}</span><NodeIcon aria-hidden="true" className="h-4 w-4 shrink-0" />
                </button>
              );
            })}
          </div>
        </section>

        {selectedNode && state && StateIcon && (
          <aside aria-labelledby="concept-detail-title" className="space-y-4">
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-400">Concept details</p>
                  <h2 id="concept-detail-title" className="mt-1 text-xl font-semibold text-slate-950">{selectedNode.title}</h2>
                </div>
                <span className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold ${state.badge}`}><StateIcon aria-hidden="true" className="h-3.5 w-3.5" />{state.label}</span>
              </div>
              <p className="mt-3 text-sm leading-6 text-slate-600">
                {selectedNode.source_type === "uploaded" && selectedNode.analysis_source === "unavailable"
                  ? "Summary unavailable: the extracted lecture text was not reliable enough to summarize."
                  : selectedNode.summary}
              </p>

              <div className="mt-5">
                <div className="mb-2 flex justify-between text-xs"><span className="font-semibold text-slate-600">Assessment mastery</span><span className="font-bold tabular-nums text-slate-900">{masteryPercent === null ? "Not assessed" : `${masteryPercent}%`}</span></div>
                <div role="progressbar" aria-label={`${selectedNode.title} mastery`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={masteryPercent ?? undefined} className="h-2.5 overflow-hidden rounded-full bg-slate-100">
                  <div className={`h-full rounded-full transition-all ${selectedNode.state === "mastered" ? "bg-emerald-500" : selectedNode.state === "in_progress" ? "bg-sky-500" : selectedNode.state === "unlocked" ? "bg-indigo-500" : "bg-slate-400"}`} style={{ width: `${masteryPercent ?? 0}%` }} />
                </div>
              </div>

              <div className="mt-5 border-t border-slate-100 pt-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Required prerequisites</p>
                {prerequisites.length ? (
                  <ul className="mt-2 space-y-2">
                    {prerequisites.map((prerequisite) => {
                      const ParentIcon = STATE_STYLE[prerequisite.state].icon;
                      return <li key={prerequisite.id} className="flex items-center justify-between gap-2 text-sm text-slate-700"><span>{prerequisite.title}</span><span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] ${STATE_STYLE[prerequisite.state].badge}`}><ParentIcon aria-hidden="true" className="h-3 w-3" />{STATE_STYLE[prerequisite.state].label}</span></li>;
                    })}
                  </ul>
                ) : <p className="mt-2 text-sm text-slate-600">{selectedNode.source_type === "uploaded" ? "No prerequisites confirmed." : "Foundational concept — no prerequisites."}</p>}
                {suggestedPrerequisites.length > 0 && (
                  <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3">
                    <p className="text-xs font-semibold uppercase tracking-wide text-amber-900">Suggested prerequisites · not confirmed</p>
                    <ul className="mt-2 space-y-2 text-sm text-amber-950">
                      {suggestedPrerequisites.map(({ edge, node }) => <li key={edge.edge_id}><span className="font-medium">{node.title}</span><span className="block text-xs text-amber-800">Suggestion only; it does not affect unlocking.</span></li>)}
                    </ul>
                  </div>
                )}
              </div>
              <p className="mt-4 rounded-xl bg-slate-50 p-3 text-sm leading-5 text-slate-700">{unlockGuidance(selectedNode)}</p>

              <div className="mt-4 flex flex-wrap gap-2">
                <Link to={selectedNode.slide_ids?.length ? `/slides/${selectedNode.slide_ids[0]}` : `/slides?concept_id=${encodeURIComponent(selectedNode.id)}`} className="inline-flex min-h-9 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"><BookOpen aria-hidden="true" className="h-3.5 w-3.5" />Study slides</Link>
                {studentProgress.badges.map((badge) => badge.badge_id).includes("peer_mentor") && (
                  <span className="inline-flex min-h-9 items-center gap-1.5 rounded-lg bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-800"><Award aria-hidden="true" className="h-3.5 w-3.5" />Peer Mentor</span>
                )}
              </div>
            </section>

            {selectedNode.state === "locked" ? (
              <section className="rounded-2xl border border-slate-200 bg-slate-50 p-5 text-sm leading-5 text-slate-700">
                Complete the listed prerequisite concepts to unlock this assessment. You can request peer support below.
              </section>
            ) : (
              <AssessmentPanel
                key={`${selectedUser.id}:${selectedNode.id}`}
                studentId={selectedUser.id}
                concept={selectedNode}
                graphNodes={conceptGraph.nodes}
                onProgressUpdated={refreshStudentProgress}
              />
            )}
            <PeerMentorPanel
              key={`peer:${selectedUser.id}:${selectedNode.id}`}
              studentId={selectedUser.id}
              concept={selectedNode}
              graphNodes={conceptGraph.nodes}
              onProgressUpdated={refreshStudentProgress}
            />
          </aside>
        )}
      </div>

      <p className="text-xs leading-5 text-slate-500">Graph edges, mastery, and node states come from the backend. An assessment may award 20 XP per newly correct answer and a one-time 60 XP first-mastery bonus. Peer-help rewards are issued only after a recorded successful outcome.</p>
    </div>
  );
}
