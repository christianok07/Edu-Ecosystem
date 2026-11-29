import { AlertCircle, CheckCircle2, Handshake, LoaderCircle, UsersRound } from "lucide-react";
import { useState } from "react";
import { apiClient, ApiError } from "../../api/client";
import type {
  GraphNode,
  PeerHelpCompleteResponse,
  PeerHelpStartResponse,
  PeerMatchItem,
  PeerMatchResponse,
} from "../../types/api";

function errorText(error: unknown): string {
  if (error instanceof ApiError) return error.detail;
  return error instanceof Error ? error.message : "Peer support is temporarily unavailable.";
}

export function PeerMentorPanel({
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
  const [matches, setMatches] = useState<PeerMatchResponse | null>(null);
  const [activeIntervention, setActiveIntervention] = useState<{
    response: PeerHelpStartResponse;
    mentor: PeerMatchItem;
  } | null>(null);
  const [completion, setCompletion] = useState<PeerHelpCompleteResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isSearching, setIsSearching] = useState(false);
  const [workingMentorId, setWorkingMentorId] = useState<string | null>(null);

  async function findMentors() {
    setError(null);
    setCompletion(null);
    setIsSearching(true);
    try {
      setMatches(await apiClient.matchPeers({ userId: studentId, conceptId: concept.id }));
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setIsSearching(false);
    }
  }

  async function startHelp(mentor: PeerMatchItem) {
    setError(null);
    setWorkingMentorId(mentor.user_id);
    try {
      const response = await apiClient.startPeerHelp({
        user_id: studentId,
        mentor_id: mentor.user_id,
        concept_id: concept.id,
      });
      setActiveIntervention({ response, mentor });
      setCompletion(null);
      setMatches(null);
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setWorkingMentorId(null);
    }
  }

  async function recordOutcome(successful: boolean) {
    if (!activeIntervention) return;
    setError(null);
    setWorkingMentorId(activeIntervention.mentor.user_id);
    let result: PeerHelpCompleteResponse;
    try {
      result = await apiClient.completePeerHelp(
        activeIntervention.response.intervention_id,
        successful
      );
      setCompletion(result);
      setActiveIntervention(null);
    } catch (reason) {
      setError(errorText(reason));
      setWorkingMentorId(null);
      return;
    } finally {
      setWorkingMentorId(null);
    }
    try {
      await onProgressUpdated();
    } catch (reason) {
      setError(`Outcome recorded, but progress could not refresh: ${errorText(reason)}`);
    }
  }

  const focusId = matches?.diagnosis.focus_concept_id;
  const focusTitle = graphNodes.find((node) => node.id === focusId)?.title ?? focusId;

  return (
    <section aria-labelledby="peer-title" className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
      <div className="flex items-start gap-3">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-violet-50 text-violet-700">
          <UsersRound aria-hidden="true" className="h-5 w-5" />
        </span>
        <div className="flex-1">
          <h3 id="peer-title" className="font-semibold text-slate-900">Prerequisite-aware peer support</h3>
          <p className="mt-1 text-sm leading-5 text-slate-600">
            Suggestions must demonstrate at least 80% mastery of the diagnosed support concept and all its prerequisites.
          </p>
        </div>
      </div>

      {!activeIntervention && !completion && (
        <button
          type="button"
          onClick={() => void findMentors()}
          disabled={isSearching || workingMentorId !== null}
          className="mt-4 inline-flex min-h-10 items-center justify-center gap-2 rounded-xl border border-violet-200 bg-violet-50 px-4 py-2 text-sm font-semibold text-violet-800 transition hover:bg-violet-100 disabled:cursor-wait disabled:opacity-60"
        >
          {isSearching ? <LoaderCircle aria-hidden="true" className="h-4 w-4 animate-spin" /> : <UsersRound aria-hidden="true" className="h-4 w-4" />}
          {isSearching ? "Checking eligibility…" : "Find eligible peer mentors"}
        </button>
      )}

      {error && <p role="alert" className="mt-4 flex gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"><AlertCircle aria-hidden="true" className="h-4 w-4 shrink-0" />{error}</p>}

      {matches && (
        <div className="mt-4 space-y-3">
          <p className="text-xs text-slate-600">
            Diagnosis focuses on <strong>{focusTitle}</strong>. Required mastery: {matches.required_concepts.map((id) => graphNodes.find((node) => node.id === id)?.title ?? id).join(" · ")}.
          </p>
          {matches.matches.length === 0 ? (
            <p className="rounded-xl bg-slate-50 p-3 text-sm text-slate-600">No opted-in, available peer currently meets every mastery requirement.</p>
          ) : matches.matches.map((mentor) => (
            <article key={mentor.user_id} className="rounded-xl border border-slate-200 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="font-semibold text-slate-900">{mentor.name}</p>
                  <p className="mt-1 text-xs text-slate-500">Mentoring load {mentor.current_mentoring_load}/{mentor.mentoring_capacity}</p>
                </div>
                <button
                  type="button"
                  onClick={() => void startHelp(mentor)}
                  disabled={workingMentorId !== null}
                  className="inline-flex min-h-9 items-center gap-2 rounded-lg bg-violet-700 px-3 py-2 text-xs font-semibold text-white transition hover:bg-violet-800 disabled:opacity-60"
                >
                  {workingMentorId === mentor.user_id && <LoaderCircle aria-hidden="true" className="h-3.5 w-3.5 animate-spin" />}
                  Start peer-help intervention
                </button>
              </div>
              <p className="mt-2 text-xs leading-5 text-slate-600">{mentor.reason}</p>
            </article>
          ))}
        </div>
      )}

      {activeIntervention && (
        <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4">
          <p className="flex items-center gap-2 font-semibold text-amber-950"><Handshake aria-hidden="true" className="h-4 w-4" />Support started with {activeIntervention.mentor.name}</p>
          <p className="mt-1 text-sm text-amber-900">Starting an intervention earns no reward. Record its outcome after the learning support is completed.</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" onClick={() => void recordOutcome(true)} disabled={workingMentorId !== null} className="inline-flex min-h-9 items-center gap-2 rounded-lg bg-emerald-700 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-60">
              {workingMentorId && <LoaderCircle aria-hidden="true" className="h-3.5 w-3.5 animate-spin" />}Record successful help
            </button>
            <button type="button" onClick={() => void recordOutcome(false)} disabled={workingMentorId !== null} className="min-h-9 rounded-lg border border-amber-300 bg-white px-3 py-2 text-xs font-semibold text-amber-900 hover:bg-amber-100 disabled:opacity-60">
              Record unsuccessful
            </button>
          </div>
        </div>
      )}

      {completion && (
        <div role="status" className={`mt-4 rounded-xl border p-4 ${completion.successful ? "border-emerald-200 bg-emerald-50 text-emerald-900" : "border-slate-200 bg-slate-50 text-slate-700"}`}>
          <p className="flex items-center gap-2 font-semibold"><CheckCircle2 aria-hidden="true" className="h-4 w-4" />{completion.successful ? "Successful peer-help outcome recorded" : "Unsuccessful outcome recorded"}</p>
          {completion.successful ? (
            <p className="mt-1 text-sm">You earned {completion.learner_xp_earned} XP. Your mentor earned {completion.mentor_xp_earned} XP{completion.mentor_badge_awarded ? " and the Peer Mentor badge" : ""}.</p>
          ) : (
            <p className="mt-1 text-sm">No XP or badge was awarded for this outcome.</p>
          )}
        </div>
      )}
    </section>
  );
}
