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
  DocumentMetadata,
  DocumentPrerequisite,
  ModuleSummary,
  MentorPreferencesRequest,
  MentorPreferencesResponse,
  PeerHelpCompleteResponse,
  PeerHelpRequest,
  PeerHelpStartResponse,
  PeerMatchResponse,
  ResetDemoResponse,
  ResetSimulatedConfusionResponse,
  ReclassifiedDocumentResponse,
  RegeneratedDocumentAnalysisResponse,
  SimulateConfusionResponse,
  Slide,
  StudentProgressResponse,
  User,
  UploadedDocumentResponse,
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
  const isMultipartBody =
    typeof FormData !== "undefined" && init?.body instanceof FormData;
  if (init?.body && !isMultipartBody && !headers.has("Content-Type")) {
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

  getModules(): Promise<ModuleSummary[]> {
    return request<ModuleSummary[]>("/api/modules");
  },

  getModuleDocuments(moduleId: string): Promise<DocumentMetadata[]> {
    return request<DocumentMetadata[]>(
      `/api/modules/${encodeURIComponent(moduleId)}/documents`
    );
  },

  uploadModuleDocument(
    moduleId: string,
    file: File,
    conceptId: string,
    lecturerId: string
  ): Promise<UploadedDocumentResponse> {
    const body = new FormData();
    body.append("file", file);
    body.append("concept_id", conceptId);
    body.append("lecturer_id", lecturerId);
    return request<UploadedDocumentResponse>(
      `/api/modules/${encodeURIComponent(moduleId)}/documents`,
      { method: "POST", body }
    );
  },

  reclassifyModuleDocument(
    moduleId: string,
    documentId: string,
    lecturerId: string
  ): Promise<ReclassifiedDocumentResponse> {
    const body = new FormData();
    body.append("lecturer_id", lecturerId);
    return request<ReclassifiedDocumentResponse>(
      `/api/modules/${encodeURIComponent(moduleId)}/documents/${encodeURIComponent(documentId)}/reclassify`,
      { method: "POST", body }
    );
  },

  regenerateDocumentAnalysis(moduleId: string, documentId: string, lecturerId: string): Promise<RegeneratedDocumentAnalysisResponse> {
    const body = new FormData();
    body.append("lecturer_id", lecturerId);
    return request<RegeneratedDocumentAnalysisResponse>(
      `/api/modules/${encodeURIComponent(moduleId)}/documents/${encodeURIComponent(documentId)}/regenerate-analysis`,
      { method: "POST", body }
    );
  },

  confirmDocumentPrerequisite(moduleId: string, edgeId: number, lecturerId: string): Promise<DocumentPrerequisite> {
    return request<DocumentPrerequisite>(
      `/api/modules/${encodeURIComponent(moduleId)}/prerequisites/${edgeId}/confirm`,
      { method: "PATCH", body: JSON.stringify({ lecturer_id: lecturerId }) }
    );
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

  getModuleSlides(moduleId: string): Promise<Slide[]> {
    return request<Slide[]>(
      `/api/slides?module_id=${encodeURIComponent(moduleId)}`
    );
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

  getDashboardSummary(documentId?: string): Promise<DashboardSummaryResponse> {
    const query = documentId ? `?document_id=${encodeURIComponent(documentId)}` : "";
    return request<DashboardSummaryResponse>(`/api/dashboard/summary${query}`);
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

  simulateConfusion(count = 20, documentId?: string): Promise<SimulateConfusionResponse> {
    return request<SimulateConfusionResponse>("/api/demo/simulate-confusion", {
      method: "POST",
      body: JSON.stringify({ count, ...(documentId ? { document_id: documentId } : {}) }),
    });
  },

  resetDemo(): Promise<ResetDemoResponse> {
    return request<ResetDemoResponse>("/api/demo/reset", {
      method: "POST",
    });
  },

  resetSimulatedConfusion(): Promise<ResetSimulatedConfusionResponse> {
    return request<ResetSimulatedConfusionResponse>("/api/demo/reset-simulated-confusion", {
      method: "POST",
    });
  },
};
