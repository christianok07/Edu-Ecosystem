import {
  ArrowUpRight,
  Award,
  BookOpen,
  CheckCircle2,
  Clock3,
  GitBranch,
  LockKeyhole,
  RefreshCw,
  Sparkles,
  UnlockKeyhole,
  type LucideIcon,
} from "lucide-react";
import { Link } from "react-router-dom";
import { MentorPreferencesCard } from "../components/dashboard/MentorPreferencesCard";
import { useAppContext } from "../state/AppContext";
import type { GraphNode } from "../types/api";

const statePresentation = {
  mastered: {
    label: "Mastered",
    badge: "border-emerald-200 bg-emerald-50 text-emerald-800",
    bar: "bg-emerald-500",
    icon: CheckCircle2,
  },
  unlocked: {
    label: "Unlocked",
    badge: "border-indigo-200 bg-indigo-50 text-indigo-800",
    bar: "bg-indigo-500",
    icon: UnlockKeyhole,
  },
  in_progress: {
    label: "In progress",
    badge: "border-sky-200 bg-sky-50 text-sky-800",
    bar: "bg-sky-500",
    icon: Clock3,
  },
  locked: {
    label: "Locked",
    badge: "border-slate-200 bg-slate-100 text-slate-600",
    bar: "bg-slate-400",
    icon: LockKeyhole,
  },
} as const;

function StatCard({
  label,
  value,
  detail,
  icon: Icon,
  tone,
}: {
  label: string;
  value: number | string;
  detail: string;
  icon: LucideIcon;
  tone: string;
}) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm transition-shadow hover:shadow-md sm:p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-sm font-medium text-slate-500">{label}</p>
          <p className="mt-2 text-3xl font-semibold tracking-tight text-slate-900 tabular-nums">
            {value}
          </p>
          <p className="mt-1 text-xs text-slate-500">{detail}</p>
        </div>
        <span className={`flex h-10 w-10 items-center justify-center rounded-xl ${tone}`}>
          <Icon aria-hidden="true" className="h-5 w-5" />
        </span>
      </div>
    </div>
  );
}

function ConceptCard({
  concept,
  prerequisites,
}: {
  concept: GraphNode;
  prerequisites: string[];
}) {
  const presentation = statePresentation[concept.state];
  const StateIcon = presentation.icon;
  const masteryPercent =
    concept.mastery === null ? null : Math.round(concept.mastery * 100);

  return (
    <article className="flex h-full flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:border-indigo-200 hover:shadow-md sm:p-6">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-400">
            {concept.source_type === "uploaded" ? "Uploaded lecture" : concept.id.replaceAll("_", " ")}
          </p>
          <h3 className="mt-1.5 text-lg font-semibold leading-6 text-slate-900">
            {concept.title}
          </h3>
        </div>
        <span
          className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold ${presentation.badge}`}
        >
          <StateIcon aria-hidden="true" className="h-3.5 w-3.5" />
          {presentation.label}
        </span>
      </div>

      <p className="mt-3 min-h-10 text-sm leading-5 text-slate-600">
        {concept.summary}
      </p>

      <div className="mt-5">
        <div className="mb-2 flex items-baseline justify-between gap-3">
          <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
            Mastery
          </span>
          <span className="text-sm font-semibold tabular-nums text-slate-800">
            {masteryPercent === null ? "Not assessed" : `${masteryPercent}%`}
          </span>
        </div>
        <div
          aria-label={`${concept.title} mastery progress`}
          aria-valuemax={100}
          aria-valuemin={0}
          aria-valuenow={masteryPercent ?? undefined}
          aria-valuetext={masteryPercent === null ? "Not assessed" : `${masteryPercent}%`}
          className="h-2.5 overflow-hidden rounded-full bg-slate-100"
          role="progressbar"
        >
          <div
            className={`h-full rounded-full transition-[width] duration-500 ${presentation.bar}`}
            style={{ width: `${masteryPercent ?? 0}%` }}
          />
        </div>
      </div>

      <div className="mt-5 border-t border-slate-100 pt-4">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          Prerequisites
        </p>
        <p className="mt-1.5 min-h-5 text-sm text-slate-700">
          {prerequisites.length ? prerequisites.join(", ") : "Foundational concept"}
        </p>
        {concept.source_type === "uploaded" && <p className="mt-2 text-xs font-medium text-indigo-700">Uploaded lecture learning node</p>}
      </div>

      <div className="mt-auto flex flex-wrap gap-2 pt-5">
        <Link
          className="inline-flex min-h-10 flex-1 items-center justify-center gap-2 rounded-lg bg-indigo-700 px-3 py-2 text-sm font-semibold text-white transition-colors hover:bg-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-700"
          to={concept.slide_ids?.length ? `/slides/${concept.slide_ids[0]}` : `/slides?concept_id=${encodeURIComponent(concept.id)}`}
        >
          <BookOpen aria-hidden="true" className="h-4 w-4" />
          Study Slides
        </Link>
        <Link
          aria-label={`View ${concept.title} in the skill tree`}
          className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition-colors hover:border-indigo-200 hover:bg-indigo-50 hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-700"
          to={`/tree?concept_id=${encodeURIComponent(concept.id)}`}
        >
          <GitBranch aria-hidden="true" className="h-4 w-4" />
          <span className="hidden sm:inline">View Skill Tree</span>
          <span className="sm:hidden">Tree</span>
        </Link>
      </div>
    </article>
  );
}

export function StudentDashboardPage() {
  const {
    selectedUser,
    studentProgress,
    conceptGraph,
    isProgressLoading,
    refreshStudentProgress,
  } = useAppContext();

  if (!selectedUser) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-600 shadow-sm">
        Loading demo student profile…
      </div>
    );
  }

  if (selectedUser.role !== "student") {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h1 className="text-lg font-semibold text-slate-900">Student Dashboard</h1>
        <p className="mt-1 text-sm leading-6 text-slate-600">
          You are viewing as <strong>{selectedUser.name}</strong>. Select a student
          persona in the header to see their learning progress.
        </p>
      </div>
    );
  }

  const progressReady = studentProgress?.user_id === selectedUser.id;
  const graphReady = progressReady && conceptGraph !== null;
  const masteredCount = progressReady ? studentProgress.mastered_concepts.length : 0;
  const conceptCount = graphReady ? conceptGraph.nodes.length : 0;
  const overallPercent = conceptCount
    ? Math.round((masteredCount / conceptCount) * 100)
    : 0;
  const graphNodes = conceptGraph?.nodes ?? [];
  const titleById = new Map(graphNodes.map((node) => [node.id, node.title]));

  return (
    <div className="space-y-7 sm:space-y-9">
      <section className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-semibold text-indigo-700">Your learning overview</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950 sm:text-3xl">
            Welcome back, {selectedUser.name.split(" ")[0]}
          </h1>
          <p className="mt-2 text-sm text-slate-600">
            Probability &amp; Statistics · build understanding one concept at a time.
          </p>
        </div>
        <button
          className="inline-flex min-h-10 w-fit items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-semibold text-slate-700 shadow-sm transition-colors hover:border-indigo-200 hover:bg-indigo-50 hover:text-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-700 disabled:cursor-wait disabled:opacity-60"
          disabled={isProgressLoading}
          onClick={() => void refreshStudentProgress()}
          type="button"
        >
          <RefreshCw aria-hidden="true" className={`h-4 w-4 ${isProgressLoading ? "animate-spin" : ""}`} />
          Refresh progress
        </button>
      </section>

      <section className="overflow-hidden rounded-3xl bg-gradient-to-br from-indigo-950 via-indigo-900 to-violet-900 p-5 text-white shadow-lg shadow-indigo-950/10 sm:p-7">
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-center">
          <div>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-sm font-medium text-indigo-200">Overall learning progress</p>
                <p className="mt-2 text-3xl font-semibold tracking-tight tabular-nums sm:text-4xl">
                  {isProgressLoading || !graphReady ? "—" : `${overallPercent}%`}
                </p>
              </div>
              <div className="rounded-2xl border border-white/15 bg-white/10 px-4 py-3 text-right backdrop-blur-sm">
                <p className="text-xs font-medium uppercase tracking-wide text-indigo-200">Total XP</p>
                <p className="mt-1 inline-flex items-center gap-1.5 text-xl font-semibold tabular-nums">
                  <Sparkles aria-hidden="true" className="h-4 w-4 text-amber-300" />
                  {isProgressLoading || !progressReady ? "—" : studentProgress.total_xp}
                </p>
              </div>
            </div>
            <div className="mt-5 h-3 overflow-hidden rounded-full bg-white/15">
              <div
                className="h-full rounded-full bg-gradient-to-r from-cyan-300 to-emerald-300 transition-[width] duration-500"
                style={{ width: `${graphReady ? overallPercent : 0}%` }}
              />
            </div>
            <p className="mt-2.5 text-sm text-indigo-100">
              {isProgressLoading || !graphReady
                ? "Loading your progress…"
                : `${masteredCount} of ${conceptCount} concepts mastered`}
            </p>
          </div>

          <div className="flex items-center gap-3 rounded-2xl border border-white/15 bg-white/10 p-4 lg:min-w-52">
            <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-amber-300/15 text-amber-200">
              <Award aria-hidden="true" className="h-6 w-6" />
            </span>
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-indigo-200">Badges earned</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums">
                {isProgressLoading || !progressReady ? "—" : studentProgress.badges.length}
              </p>
            </div>
          </div>
        </div>
      </section>

      <section aria-label="Progress summary" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard
          detail="Concepts at mastery threshold"
          icon={CheckCircle2}
          label="Mastered"
          tone="bg-emerald-50 text-emerald-700"
          value={isProgressLoading || !progressReady ? "—" : studentProgress.mastered_concepts.length}
        />
        <StatCard
          detail="Ready to study next"
          icon={UnlockKeyhole}
          label="Unlocked"
          tone="bg-indigo-50 text-indigo-700"
          value={isProgressLoading || !progressReady ? "—" : studentProgress.unlocked_concepts.length}
        />
        <StatCard
          detail="Assessment started; continue toward mastery"
          icon={Clock3}
          label="In progress"
          tone="bg-sky-50 text-sky-700"
          value={isProgressLoading || !progressReady ? "—" : studentProgress.in_progress_concepts.length}
        />
        <StatCard
          detail="Waiting on prerequisites"
          icon={LockKeyhole}
          label="Locked"
          tone="bg-slate-100 text-slate-600"
          value={isProgressLoading || !progressReady ? "—" : studentProgress.locked_concepts.length}
        />
        <StatCard
          detail="Recognition for learning support"
          icon={Award}
          label="Badges earned"
          tone="bg-amber-50 text-amber-700"
          value={isProgressLoading || !progressReady ? "—" : studentProgress.badges.length}
        />
      </section>

      <section>
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-sm font-semibold text-indigo-700">Your concept map</p>
            <h2 className="mt-1 text-xl font-semibold tracking-tight text-slate-950 sm:text-2xl">
              Progress by concept
            </h2>
          </div>
          <p className="text-sm text-slate-500">
            States and prerequisites are provided by the learning graph.
          </p>
        </div>

        {isProgressLoading && !graphReady ? (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {Array.from({ length: 5 }, (_, index) => (
              <div key={index} className="h-72 animate-pulse rounded-2xl border border-slate-200 bg-white" />
            ))}
          </div>
        ) : graphReady ? (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {conceptGraph.nodes.map((concept) => {
              const prerequisites = conceptGraph.edges
                .filter((edge) => edge.target === concept.id)
                .map((edge) => titleById.get(edge.source) ?? edge.source);
              return (
                <ConceptCard
                  key={concept.id}
                  concept={concept}
                  prerequisites={prerequisites}
                />
              );
            })}
          </div>
        ) : (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-6 text-sm text-slate-600">
            Progress is unavailable right now. Use “Refresh progress” to try again.
          </div>
        )}
      </section>

      <section className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-amber-50 text-amber-700">
              <Award aria-hidden="true" className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-slate-900">Your badges</h2>
              <p className="mt-1 text-sm text-slate-600">Milestones recorded on your learning profile.</p>
            </div>
          </div>
          {isProgressLoading ? (
            <p className="mt-5 text-sm text-slate-500">Loading badges…</p>
          ) : progressReady && studentProgress.badges.length ? (
            <ul className="mt-5 space-y-2">
              {studentProgress.badges.map((badge) => (
                <li key={badge.badge_id} className="flex items-center justify-between gap-3 rounded-xl bg-amber-50/70 px-4 py-3">
                  <span className="inline-flex items-center gap-2 text-sm font-semibold capitalize text-amber-900">
                    <Award aria-hidden="true" className="h-4 w-4 text-amber-600" />
                    {badge.badge_id.replaceAll("_", " ")}
                  </span>
                  <span className="text-xs text-amber-800">
                    {new Date(badge.awarded_at).toLocaleDateString()}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-5 rounded-xl bg-slate-50 px-4 py-3 text-sm text-slate-600">
              No badges earned yet. Your achievements will appear here.
            </p>
          )}
          <Link
            className="mt-4 inline-flex items-center gap-1.5 text-sm font-semibold text-indigo-700 hover:text-indigo-900"
            to="/tree"
          >
            Explore your skill tree <ArrowUpRight aria-hidden="true" className="h-4 w-4" />
          </Link>
        </div>

        <MentorPreferencesCard />
      </section>

      <div className="flex items-start gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs leading-5 text-slate-500">
        <Clock3 aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" />
        <p>
          {progressReady && studentProgress.is_demo_profile
            ? `Demo profile: starting XP and mastery include seeded values${studentProgress.has_assessment_activity || studentProgress.has_peer_help_activity ? "; saved assessment and peer-help activity is also reflected" : ". Complete assessments or peer-help interventions to add saved activity"}.`
            : "Mastery, unlocks, and rewards shown here come from your saved backend progress."}
        </p>
      </div>
    </div>
  );
}
