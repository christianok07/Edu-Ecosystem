import type {
  AssessmentQuestion,
  AssessmentSubmission,
  AssessmentSubmitResponse,
  ConceptGraphResponse,
  ConfusionPulseResponse,
  ConfusionRequest,
  ConfusionResponse,
  DashboardSummaryResponse,
  HealthResponse,
  MentorPreferencesRequest,
  MentorPreferencesResponse,
  PeerHelpCompleteResponse,
  PeerHelpRequest,
  PeerHelpStartResponse,
  PeerMatchResponse,
  ResetDemoResponse,
  SimulateConfusionResponse,
  Slide,
  StudentProgressResponse,
  User,
} from "../types/api";

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let response: Response;
  try {
    response = await fetch(path, { ...init, headers });
  } catch (err) {
    const message =
      err instanceof Error ? err.message : "Network request failed";
    throw new ApiError(0, `Unable to reach backend (${message})`);
  }

  const contentType = response.headers.get("content-type") ?? "";
  const isJson = contentType.includes("application/json");

  if (!response.ok) {
    let detail = `Request failed with status ${response.status}`;
    if (isJson) {
      try {
        const body = (await response.json()) as { detail?: unknown };
        if (typeof body.detail === "string" && body.detail.trim()) {
          detail = body.detail;
        }
      } catch {
        // Keep status-based fallback message.
      }
    }
    throw new ApiError(response.status, detail);
  }

  if (!isJson) {
    throw new ApiError(
      response.status,
      "Unexpected non-JSON response from backend"
    );
  }

  return (await response.json()) as T;
}

export const apiClient = {
  getHealth(): Promise<HealthResponse> {
    return request<HealthResponse>("/api/health");
  },

  getUsers(): Promise<User[]> {
    return request<User[]>("/api/users");
  },

  updateMentorPreferences(
    userId: string,
    payload: MentorPreferencesRequest
  ): Promise<MentorPreferencesResponse> {
    return request<MentorPreferencesResponse>(
      `/api/users/${encodeURIComponent(userId)}/mentor-preferences`,
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      }
    );
  },

  getSlides(conceptId?: string): Promise<Slide[]> {
    const query = conceptId
      ? `?concept_id=${encodeURIComponent(conceptId)}`
      : "";
    return request<Slide[]>(`/api/slides${query}`);
  },

  getConceptGraph(userId: string): Promise<ConceptGraphResponse> {
    return request<ConceptGraphResponse>(
      `/api/concepts/graph?user_id=${encodeURIComponent(userId)}`
    );
  },

  getStudentProgress(studentId: string): Promise<StudentProgressResponse> {
    return request<StudentProgressResponse>(
      `/api/students/${encodeURIComponent(studentId)}/progress`
    );
  },

  submitConfusion(payload: ConfusionRequest): Promise<ConfusionResponse> {
    return request<ConfusionResponse>("/api/confusion", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getConfusionPulse(): Promise<ConfusionPulseResponse> {
    return request<ConfusionPulseResponse>("/api/confusion/pulse");
  },

  getDashboardSummary(): Promise<DashboardSummaryResponse> {
    return request<DashboardSummaryResponse>("/api/dashboard/summary");
  },

  matchPeers(params: {
    userId: string;
    conceptId: string;
    highlightedTerm?: string | null;
    slideId?: number | null;
  }): Promise<PeerMatchResponse> {
    const query = new URLSearchParams({
      user_id: params.userId,
      concept_id: params.conceptId,
    });
    if (params.highlightedTerm) {
      query.set("highlighted_term", params.highlightedTerm);
    }
    if (params.slideId !== undefined && params.slideId !== null) {
      query.set("slide_id", String(params.slideId));
    }
    return request<PeerMatchResponse>(`/api/peers/match?${query.toString()}`);
  },

  startPeerHelp(payload: PeerHelpRequest): Promise<PeerHelpStartResponse> {
    return request<PeerHelpStartResponse>("/api/peer-help", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  completePeerHelp(
    interventionId: number,
    successful: boolean
  ): Promise<PeerHelpCompleteResponse> {
    return request<PeerHelpCompleteResponse>(
      `/api/peer-help/${encodeURIComponent(String(interventionId))}/complete`,
      {
        method: "POST",
        body: JSON.stringify({ successful }),
      }
    );
  },

  getAssessments(conceptId?: string): Promise<AssessmentQuestion[]> {
    const query = conceptId
      ? `?concept_id=${encodeURIComponent(conceptId)}`
      : "";
    return request<AssessmentQuestion[]>(`/api/assessments${query}`);
  },

  submitAssessment(
    payload: AssessmentSubmission
  ): Promise<AssessmentSubmitResponse> {
    return request<AssessmentSubmitResponse>("/api/assessments/submit", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  simulateConfusion(count = 5): Promise<SimulateConfusionResponse> {
    return request<SimulateConfusionResponse>("/api/demo/simulate-confusion", {
      method: "POST",
      body: JSON.stringify({ count }),
    });
  },

  resetDemo(): Promise<ResetDemoResponse> {
    return request<ResetDemoResponse>("/api/demo/reset", {
      method: "POST",
    });
  },
};
