import {
  Activity,
  AlertCircle,
  CheckCircle2,
  FileText,
  FileUp,
  LoaderCircle,
  Play,
  RefreshCw,
  Trash2,
  Upload,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { apiClient, ApiError } from "../api/client";
import { useAppContext } from "../state/AppContext";
import type {
  DocumentMetadata,
  DashboardSummaryResponse,
  ModuleSummary,
  ReclassifiedDocumentResponse,
  Slide,
  UploadedDocumentResponse,
} from "../types/api";

const CONCEPT_TITLES: Record<string, string> = {
  prob_basics: "Probability Basics",
  pdf: "Probability Density Function (PDF)",
  cdf: "Cumulative Distribution Function (CDF)",
  expected_value: "Expected Value",
  variance: "Variance",
};

function messageFor(error: unknown, fallback: string): string {
  if (error instanceof ApiError) return error.detail;
  return error instanceof Error ? error.message : fallback;
}

function formatDate(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Upload date unavailable"
    : date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

function documentTitle(filename: string): string {
  return filename.replace(/\.pdf$/i, "");
}

export function LecturerDashboardPage() {
  const { selectedUser } = useAppContext();
  const isLecturer = selectedUser?.role === "lecturer";
  const lecturerId = isLecturer ? selectedUser.id : "";
  const [modules, setModules] = useState<ModuleSummary[]>([]);
  const [moduleId, setModuleId] = useState("");
  const [moduleSlides, setModuleSlides] = useState<Slide[]>([]);
  const [documents, setDocuments] = useState<DocumentMetadata[]>([]);
  const [conceptId, setConceptId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [isLoadingModules, setIsLoadingModules] = useState(true);
  const [isLoadingDocuments, setIsLoadingDocuments] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [reclassifyingId, setReclassifyingId] = useState<string | null>(null);
  const [regeneratingId, setRegeneratingId] = useState<string | null>(null);
  const [confirmingEdgeId, setConfirmingEdgeId] = useState<number | null>(null);
  const [moduleError, setModuleError] = useState<string | null>(null);
  const [documentsError, setDocumentsError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [dashboardSummary, setDashboardSummary] = useState<DashboardSummaryResponse | null>(null);
  const [isLoadingAnalytics, setIsLoadingAnalytics] = useState(true);
  const [simulationAction, setSimulationAction] = useState<"simulate" | "clear" | null>(null);
  const [simulationDocumentId, setSimulationDocumentId] = useState("all");
  const [analyticsError, setAnalyticsError] = useState<string | null>(null);
  const [simulationMessage, setSimulationMessage] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const currentContextRef = useRef({ moduleId, lecturerId });
  currentContextRef.current = { moduleId, lecturerId };
  const contextIsCurrent = (expectedModuleId: string, expectedLecturerId: string) =>
    currentContextRef.current.moduleId === expectedModuleId &&
    currentContextRef.current.lecturerId === expectedLecturerId;

  const refreshAnalytics = useCallback(async () => {
    setIsLoadingAnalytics(true);
    setAnalyticsError(null);
    try {
      const documentFilter = simulationDocumentId === "all" ? undefined : simulationDocumentId;
      setDashboardSummary(await apiClient.getDashboardSummary(documentFilter));
    } catch (error) {
      setAnalyticsError(messageFor(error, "Could not load lecturer analytics."));
    } finally {
      setIsLoadingAnalytics(false);
    }
  }, [simulationDocumentId]);

  useEffect(() => {
    void refreshAnalytics();
  }, [refreshAnalytics]);

  async function handleSimulateClassroom() {
    if (!isLecturer) return;
    setAnalyticsError(null);
    setSimulationMessage(null);
    setSimulationAction("simulate");
    try {
      const selectedDocument = documents.find((document) => document.id === simulationDocumentId);
      const result = await apiClient.simulateConfusion(20, selectedDocument?.id);
      setSimulationMessage(`Recorded ${result.added_events} reports from ${result.simulated_students} distinct demo students${selectedDocument ? ` on ${selectedDocument.original_filename}` : " across the seeded lecture"}.`);
      await refreshAnalytics();
    } catch (error) {
      setAnalyticsError(messageFor(error, "The classroom simulation could not be run."));
    } finally {
      setSimulationAction(null);
    }
  }

  async function handleClearSimulation() {
    if (!isLecturer) return;
    setAnalyticsError(null);
    setSimulationMessage(null);
    setSimulationAction("clear");
    try {
      const result = await apiClient.resetSimulatedConfusion();
      setSimulationMessage(`Cleared ${result.removed_events} classroom simulation reports. Seeded reports, real reports, progress, and uploaded lecture files were preserved.`);
      await refreshAnalytics();
    } catch (error) {
      setAnalyticsError(messageFor(error, "The classroom simulation could not be cleared."));
    } finally {
      setSimulationAction(null);
    }
  }

  useEffect(() => {
    setIsUploading(false);
    setSimulationDocumentId("all");
    setReclassifyingId(null);
    setActionError(null);
    setSuccessMessage(null);
  }, [moduleId, lecturerId]);

  useEffect(() => {
    let active = true;
    setIsLoadingModules(true);
    apiClient.getModules()
      .then((items) => {
        if (!active) return;
        setModules(items);
        setModuleId((current) => items.some((item) => item.id === current)
          ? current
          : items[0]?.id ?? "");
      })
      .catch((error: unknown) => {
        if (active) setModuleError(messageFor(error, "Could not load modules."));
      })
      .finally(() => {
        if (active) setIsLoadingModules(false);
      });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!moduleId) {
      setDocuments([]);
      setModuleSlides([]);
      setConceptId("");
      return;
    }
    let active = true;
    setIsLoadingDocuments(true);
    setDocumentsError(null);
    Promise.all([apiClient.getModuleDocuments(moduleId), apiClient.getModuleSlides(moduleId)])
      .then(([uploadedDocuments, slides]) => {
        if (!active) return;
        setDocuments(uploadedDocuments);
        setModuleSlides(slides);
        const available = [...new Set(slides.map((slide) => slide.concept_id))];
        setConceptId((current) => available.includes(current) ? current : available[0] ?? "");
      })
      .catch((error: unknown) => {
        if (!active) return;
        setDocumentsError(messageFor(error, "Could not load module slides and documents."));
      })
      .finally(() => {
        if (active) setIsLoadingDocuments(false);
      });
    return () => { active = false; };
  }, [moduleId]);

  const concepts = useMemo(
    () => [...new Set(moduleSlides.map((slide) => slide.concept_id))],
    [moduleSlides]
  );

  const refreshDocuments = useCallback(async (targetModuleId: string, expectedLecturerId: string) => {
    setIsLoadingDocuments(true);
    setDocumentsError(null);
    try {
      const [latestDocuments, latestSlides] = await Promise.all([
        apiClient.getModuleDocuments(targetModuleId),
        apiClient.getModuleSlides(targetModuleId),
      ]);
      if (!contextIsCurrent(targetModuleId, expectedLecturerId)) return;
      setDocuments(latestDocuments);
      setModuleSlides(latestSlides);
      const available = [...new Set(latestSlides.map((slide) => slide.concept_id))];
      setConceptId((current) => available.includes(current) ? current : available[0] ?? "");
    } finally {
      if (contextIsCurrent(targetModuleId, expectedLecturerId)) {
        setIsLoadingDocuments(false);
      }
    }
  }, []);

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || !moduleId || !conceptId || !lecturerId || !isLecturer) return;
    const submittedModuleId = moduleId;
    const submittedLecturerId = lecturerId;
    setActionError(null);
    setSuccessMessage(null);
    setIsUploading(true);
    let result: UploadedDocumentResponse | null = null;
    try {
      result = await apiClient.uploadModuleDocument(
        submittedModuleId, file, conceptId, submittedLecturerId
      );
    } catch (error) {
      if (contextIsCurrent(submittedModuleId, submittedLecturerId)) {
        setActionError(messageFor(error, "The PDF could not be uploaded. Please try again."));
      }
    } finally {
      if (contextIsCurrent(submittedModuleId, submittedLecturerId)) {
        setIsUploading(false);
      }
    }
    if (!result || !contextIsCurrent(submittedModuleId, submittedLecturerId)) return;
    setFile(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
    setSuccessMessage(
      `${result.document.original_filename} uploaded. ${result.slides.length} PDF page${result.slides.length === 1 ? " is" : "s are"} now available in the student slide viewer.`
    );
    try {
      await refreshDocuments(submittedModuleId, submittedLecturerId);
    } catch (error) {
      if (contextIsCurrent(submittedModuleId, submittedLecturerId)) {
        setDocumentsError(`Upload succeeded, but the document list could not refresh: ${messageFor(error, "try again")}`);
      }
    }
  }

  async function handleReclassify(document: DocumentMetadata) {
    if (!moduleId || !lecturerId || !isLecturer) return;
    const selectedModule = moduleId;
    const selectedLecturer = lecturerId;
    setActionError(null);
    setSuccessMessage(null);
    setReclassifyingId(document.id);
    let response: ReclassifiedDocumentResponse | null = null;
    try {
      response = await apiClient.reclassifyModuleDocument(
        selectedModule, document.id, selectedLecturer
      );
    } catch (error) {
      if (contextIsCurrent(selectedModule, selectedLecturer)) {
        setActionError(messageFor(error, "The document could not be reclassified."));
      }
    } finally {
      if (contextIsCurrent(selectedModule, selectedLecturer)) {
        setReclassifyingId(null);
      }
    }
    if (!response || !contextIsCurrent(selectedModule, selectedLecturer)) return;
    setSuccessMessage(
      `${document.original_filename} reclassified across ${response.slides.length} page${response.slides.length === 1 ? "" : "s"}.`
    );
    try {
      await refreshDocuments(selectedModule, selectedLecturer);
    } catch (error) {
      if (contextIsCurrent(selectedModule, selectedLecturer)) {
        setDocumentsError(`Reclassification succeeded, but the document list could not refresh: ${messageFor(error, "try again")}`);
      }
    }
  }

  async function handleRegenerateAnalysis(document: DocumentMetadata) {
    if (!moduleId || !lecturerId || !isLecturer) return;
    const selectedModule = moduleId;
    const selectedLecturer = lecturerId;
    setActionError(null);
    setSuccessMessage(null);
    setRegeneratingId(document.id);
    try {
      const result = await apiClient.regenerateDocumentAnalysis(selectedModule, document.id, selectedLecturer);
      if (!contextIsCurrent(selectedModule, selectedLecturer)) return;
      const assessmentMessage = result.assessment_status === "preserved_existing_progress"
        ? " Existing assessment questions and progress were preserved."
        : result.assessment_count > 0
          ? ` ${result.assessment_count} grounded assessment question${result.assessment_count === 1 ? "" : "s"} available.`
          : " Assessment unavailable because lecture evidence was insufficient.";
      const sourceMessage = result.analysis_source === "groq" ? "Groq summary generated" : result.analysis_source === "deterministic" ? "Deterministic extractive fallback saved" : "Summary unavailable";
      const diagnostics = [result.analysis_diagnostics, result.assessment_diagnostics].filter(Boolean).join(" ");
      setSuccessMessage(`${document.original_filename}: ${sourceMessage}.${assessmentMessage}${diagnostics ? ` ${diagnostics}` : ""}`);
      await refreshDocuments(selectedModule, selectedLecturer);
    } catch (error) {
      if (contextIsCurrent(selectedModule, selectedLecturer)) setActionError(messageFor(error, "Analysis could not be regenerated."));
    } finally {
      if (contextIsCurrent(selectedModule, selectedLecturer)) setRegeneratingId(null);
    }
  }

  async function handleConfirmPrerequisite(edgeId: number) {
    if (!moduleId || !lecturerId || !isLecturer) return;
    const selectedModule = moduleId;
    const selectedLecturer = lecturerId;
    setActionError(null);
    setSuccessMessage(null);
    setConfirmingEdgeId(edgeId);
    try {
      await apiClient.confirmDocumentPrerequisite(selectedModule, edgeId, selectedLecturer);
      if (!contextIsCurrent(selectedModule, selectedLecturer)) return;
      setSuccessMessage("Prerequisite confirmed. It will now be used by student unlock rules.");
      await refreshDocuments(selectedModule, selectedLecturer);
    } catch (error) {
      if (contextIsCurrent(selectedModule, selectedLecturer)) {
        setActionError(messageFor(error, "The prerequisite could not be confirmed."));
      }
    } finally {
      if (contextIsCurrent(selectedModule, selectedLecturer)) setConfirmingEdgeId(null);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm font-medium text-indigo-700">Lecturer workspace</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-900">
          Lecturer Confusion Dashboard
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Active persona: {selectedUser?.name ?? "Loading..."} ({selectedUser?.role ?? "—"})
        </p>
      </div>

      <section aria-labelledby="upload-title" className="overflow-hidden rounded-2xl border border-indigo-100 bg-white shadow-sm">
        <div className="border-b border-indigo-100 bg-gradient-to-r from-indigo-50 to-white px-5 py-5 sm:px-6">
          <div className="flex items-start gap-3">
            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
              <FileUp aria-hidden="true" className="h-5 w-5" />
            </span>
            <div>
              <h2 id="upload-title" className="text-lg font-semibold text-slate-900">Upload Lecture Slides</h2>
              <p className="mt-1 max-w-2xl text-sm leading-6 text-slate-600">
                Add a text-based PDF to a module. Each page is classified against the module concepts and becomes available in the student slide viewer.
              </p>
            </div>
          </div>
        </div>

        <div className="space-y-4 p-5 sm:p-6">
          {!isLecturer && (
            <div className="flex gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
              <AlertCircle aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
              Switch the persona selector to the Lecturer account to upload or reclassify documents.
            </div>
          )}

          {moduleError && (
            <div role="alert" className="flex items-start justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">
              <span className="flex gap-2"><AlertCircle aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />{moduleError}</span>
            </div>
          )}

          <form onSubmit={(event) => void handleUpload(event)} className="grid gap-4 md:grid-cols-2">
            <label className="space-y-1.5 text-sm font-medium text-slate-700">
              <span>Module</span>
              <select
                value={moduleId}
                onChange={(event) => {
                  setModuleId(event.target.value);
                  setSuccessMessage(null);
                  setActionError(null);
                }}
                disabled={!isLecturer || isLoadingModules || modules.length === 0}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm outline-none transition focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 disabled:bg-slate-50 disabled:text-slate-500"
              >
                {isLoadingModules ? <option value="">Loading modules…</option> : null}
                {!isLoadingModules && modules.length === 0 ? <option value="">No modules available</option> : null}
                {modules.map((module) => <option key={module.id} value={module.id}>{module.title}</option>)}
              </select>
            </label>

            <label className="space-y-1.5 text-sm font-medium text-slate-700">
              <span>Fallback concept for ambiguous pages</span>
              <select
                value={conceptId}
                onChange={(event) => setConceptId(event.target.value)}
                disabled={!isLecturer || isLoadingDocuments || concepts.length === 0}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm outline-none transition focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 disabled:bg-slate-50 disabled:text-slate-500"
              >
                {concepts.map((id) => <option key={id} value={id}>{CONCEPT_TITLES[id] ?? id}</option>)}
              </select>
            </label>

            <label className="space-y-1.5 text-sm font-medium text-slate-700 md:col-span-2">
              <span>PDF lecture file</span>
              <input
                ref={fileInputRef}
                type="file"
                accept="application/pdf,.pdf"
                disabled={!isLecturer || isUploading}
                onChange={(event) => {
                  setFile(event.target.files?.[0] ?? null);
                  setActionError(null);
                  setSuccessMessage(null);
                }}
                className="block w-full cursor-pointer rounded-xl border border-slate-300 bg-white text-sm text-slate-700 file:mr-4 file:border-0 file:bg-slate-100 file:px-4 file:py-2.5 file:text-sm file:font-semibold file:text-slate-700 hover:file:bg-slate-200 disabled:cursor-not-allowed disabled:opacity-60"
              />
              <span className="block text-xs font-normal text-slate-500">Text-based PDFs only · maximum 10 MiB and 50 pages. Scanned/image-only PDFs are not supported.</span>
            </label>

            <div className="md:col-span-2">
              <button
                type="submit"
                disabled={!isLecturer || !moduleId || !conceptId || !file || isUploading || isLoadingDocuments}
                className="inline-flex min-h-10 items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 disabled:cursor-not-allowed disabled:bg-slate-300"
              >
                {isUploading ? <LoaderCircle aria-hidden="true" className="h-4 w-4 animate-spin" /> : <Upload aria-hidden="true" className="h-4 w-4" />}
                {isUploading ? "Uploading and processing…" : "Upload PDF"}
              </button>
            </div>
          </form>

          {actionError && (
            <div role="alert" className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm leading-5 text-rose-800">
              <AlertCircle aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{actionError}</span>
            </div>
          )}
          {successMessage && (
            <div role="status" className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm leading-5 text-emerald-800">
              <CheckCircle2 aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{successMessage}</span>
            </div>
          )}
        </div>
      </section>

      <section aria-labelledby="documents-title" className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-100 text-slate-700">
              <FileText aria-hidden="true" className="h-5 w-5" />
            </span>
            <div>
              <h2 id="documents-title" className="text-base font-semibold text-slate-900">Uploaded documents</h2>
              <p className="mt-1 text-sm text-slate-500">{modules.find((module) => module.id === moduleId)?.title ?? "Select a module"}</p>
            </div>
          </div>
          {isLoadingDocuments && <span className="inline-flex items-center gap-2 text-xs text-slate-500"><LoaderCircle className="h-4 w-4 animate-spin" />Refreshing list</span>}
        </div>

        {documentsError && <p role="alert" className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{documentsError}</p>}
        {!documentsError && !isLoadingDocuments && documents.length === 0 && (
          <p className="mt-4 rounded-xl border border-dashed border-slate-300 bg-slate-50 p-5 text-sm text-slate-600">
            No PDFs have been uploaded to this module yet.
          </p>
        )}
        {documents.length > 0 && (
          <ul className="mt-4 divide-y divide-slate-100">
            {documents.map((document) => (
              <li key={document.id} className="flex flex-col gap-3 py-4 first:pt-1 last:pb-0 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0">
                  <p className="break-words text-sm font-semibold text-slate-900">{documentTitle(document.original_filename)}</p>
                  {document.summary && <p className="mt-1 max-w-2xl text-xs leading-5 text-slate-600">{document.summary}</p>}
                  <p className="mt-1 text-xs text-slate-500">
                    {document.page_count} page{document.page_count === 1 ? "" : "s"} · Uploaded {formatDate(document.uploaded_at)}
                  </p>
                  <p className="mt-1 text-[11px] text-slate-500">Summary source: {document.analysis_source === "groq" ? "Groq generated" : document.analysis_source === "deterministic" ? "Deterministic fallback" : "Unavailable"}</p>
                  {document.analysis_diagnostics && <p className="mt-1 max-w-2xl text-[11px] leading-4 text-amber-800">{document.analysis_diagnostics}</p>}
                  <p className="mt-1 text-xs text-slate-500">
                    Fallback: {CONCEPT_TITLES[document.concept_id] ?? document.concept_id}
                  </p>
                  {(document.prerequisite_relationships ?? []).filter((edge) => edge.dependent_document_id === document.id).map((edge) => (
                    <div key={edge.edge_id} className="mt-2 rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-950">
                      <p><strong>{edge.status === "confirmed" ? "Confirmed prerequisite" : "Suggested prerequisite"}:</strong> {edge.prerequisite_title} → {edge.dependent_title}</p>
                      {edge.evidence && <p className="mt-1 text-amber-900">Evidence: {edge.evidence}</p>}
                      {edge.status === "suggested" && isLecturer && <button type="button" onClick={() => void handleConfirmPrerequisite(edge.edge_id)} disabled={confirmingEdgeId !== null || isLoadingDocuments} className="mt-2 rounded-md border border-amber-300 bg-white px-2.5 py-1.5 font-semibold text-amber-900 hover:bg-amber-100 disabled:opacity-50">{confirmingEdgeId === edge.edge_id ? "Confirming…" : "Confirm prerequisite"}</button>}
                    </div>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={() => void handleReclassify(document)}
                  disabled={!isLecturer || isLoadingDocuments || isUploading || reclassifyingId !== null}
                  className="inline-flex shrink-0 items-center justify-center gap-2 self-start rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-800 disabled:cursor-not-allowed disabled:opacity-50 sm:self-auto"
                >
                  {reclassifyingId === document.id
                    ? <LoaderCircle aria-hidden="true" className="h-3.5 w-3.5 animate-spin" />
                    : <RefreshCw aria-hidden="true" className="h-3.5 w-3.5" />}
                  {reclassifyingId === document.id ? "Reclassifying…" : "Reclassify pages"}
                </button>
                <div className="flex shrink-0 flex-col gap-2 self-start sm:self-auto">
                  <button
                    type="button"
                    onClick={() => void handleRegenerateAnalysis(document)}
                    disabled={!isLecturer || isLoadingDocuments || isUploading || regeneratingId !== null}
                    className="inline-flex items-center justify-center gap-2 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-2 text-xs font-semibold text-indigo-800 transition hover:bg-indigo-100 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {regeneratingId === document.id ? <LoaderCircle aria-hidden="true" className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw aria-hidden="true" className="h-3.5 w-3.5" />}
                    {regeneratingId === document.id ? "Regenerating…" : "Regenerate summary & assessment"}
                  </button>
                  <span className="text-[11px] text-slate-500">
                    Assessment: {document.assessment_count ? `${document.assessment_count} question${document.assessment_count === 1 ? "" : "s"} (${document.assessment_source ?? "source unavailable"})` : "Unavailable"}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="pulse-title" className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-col justify-between gap-4 border-b border-slate-100 bg-gradient-to-r from-slate-50 to-white p-5 sm:flex-row sm:items-center sm:p-6">
          <div className="flex items-start gap-3">
            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-rose-50 text-rose-700"><Activity aria-hidden="true" className="h-5 w-5" /></span>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 id="pulse-title" className="text-lg font-semibold text-slate-900">Classroom Confusion Pulse</h2>
                <span className="rounded-full border border-amber-300 bg-amber-50 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-amber-900">Demo only</span>
              </div>
              <p className="mt-1 max-w-2xl text-sm leading-5 text-slate-600">Create a repeatable 20-student classroom run, then inspect anonymous concept and slide aggregates from persisted confusion records.</p>
            </div>
          </div>
          <div className="flex flex-col gap-3 sm:shrink-0">
            <label className="text-xs font-semibold text-slate-700">
              PDF for this classroom run
              <select value={simulationDocumentId} onChange={(event) => setSimulationDocumentId(event.target.value)} disabled={!isLecturer || simulationAction !== null} className="mt-1 block min-h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm font-normal text-slate-800 sm:min-w-64">
                <option value="all">Seeded Probability &amp; Statistics lecture</option>
                {documents.map((document) => <option key={document.id} value={document.id}>{document.original_filename}</option>)}
              </select>
            </label>
            <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => void handleSimulateClassroom()} disabled={!isLecturer || simulationAction !== null} className="inline-flex min-h-10 items-center justify-center gap-2 rounded-xl bg-indigo-600 px-3.5 py-2 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300">
              {simulationAction === "simulate" ? <LoaderCircle aria-hidden="true" className="h-4 w-4 animate-spin" /> : <Play aria-hidden="true" className="h-4 w-4" />}
              Simulate 20 students
            </button>
            <button type="button" onClick={() => void handleClearSimulation()} disabled={!isLecturer || simulationAction !== null} className="inline-flex min-h-10 items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50">
              {simulationAction === "clear" ? <LoaderCircle aria-hidden="true" className="h-4 w-4 animate-spin" /> : <Trash2 aria-hidden="true" className="h-4 w-4" />}
              Clear simulated reports
            </button>
            <button type="button" onClick={() => void refreshAnalytics()} disabled={isLoadingAnalytics || simulationAction !== null} aria-label="Refresh lecturer analytics" className="inline-flex min-h-10 items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 disabled:cursor-wait disabled:opacity-50">
              <RefreshCw aria-hidden="true" className={`h-4 w-4 ${isLoadingAnalytics ? "animate-spin" : ""}`} />Refresh
            </button>
            </div>
          </div>
        </div>

        <div className="space-y-5 p-5 sm:p-6">
          {!isLecturer && <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">Select the lecturer persona to run the classroom demo controls.</p>}
          <p className="text-xs leading-5 text-slate-500">Simulation runs replace the previous generated batch. For an uploaded PDF, all 20 reports use actual page slide IDs and the document learning node; only confirmed prerequisite edges can create prerequisite gaps. Clearing removes only generated classroom events; seeded and genuine reports, student progress, uploaded PDFs and slides are retained.</p>
          {simulationDocumentId !== "all" && <p className="text-xs font-semibold text-indigo-800">Hotspots below are filtered to the selected uploaded PDF. Counts remain aggregated; no student identities are shown.</p>}
          {simulationMessage && <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">{simulationMessage}</p>}
          {analyticsError && <p role="alert" className="flex gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"><AlertCircle aria-hidden="true" className="h-4 w-4 shrink-0" />{analyticsError}</p>}

          {isLoadingAnalytics && !dashboardSummary ? <p className="text-sm text-slate-500">Loading aggregate confusion data…</p> : dashboardSummary && (
            <>
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-4"><p className="text-xs font-semibold uppercase tracking-wide text-slate-500">All reports</p><p className="mt-1 text-2xl font-bold tabular-nums text-slate-900">{dashboardSummary.total_events}</p></div>
                <div className="rounded-xl border border-indigo-100 bg-indigo-50 p-4"><p className="text-xs font-semibold uppercase tracking-wide text-indigo-700">Simulated</p><p className="mt-1 text-2xl font-bold tabular-nums text-indigo-950">{dashboardSummary.simulated_event_count}</p></div>
                <div className="rounded-xl border border-emerald-100 bg-emerald-50 p-4"><p className="text-xs font-semibold uppercase tracking-wide text-emerald-700">Genuine</p><p className="mt-1 text-2xl font-bold tabular-nums text-emerald-950">{dashboardSummary.genuine_event_count}</p></div>
              </div>

              <div className="grid gap-5 xl:grid-cols-2">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">Concept hotspots</h3>
                  <p className="mt-1 text-xs text-slate-500">Aggregate counts only; no student identities are shown.</p>
                  <ul className="mt-3 space-y-3">
                    {[...dashboardSummary.by_concept].sort((a, b) => b.total_count - a.total_count || a.concept_id.localeCompare(b.concept_id)).map((concept) => {
                      const maxCount = Math.max(1, ...dashboardSummary.by_concept.map((item) => item.total_count));
                      return <li key={concept.concept_id} className="rounded-xl border border-slate-100 p-3">
                        <div className="flex items-start justify-between gap-3"><span className="text-sm font-semibold text-slate-800">{concept.title}</span><span className="text-sm font-bold tabular-nums text-slate-900">{concept.total_count}</span></div>
                        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-rose-500 transition-all" style={{ width: `${concept.total_count / maxCount * 100}%` }} /></div>
                        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-600">
                          <span>{concept.prerequisite_gap_count} prerequisite-related</span>
                          <span>{concept.direct_confusion_count} direct/current-topic</span>
                          {concept.prerequisite_gap_student_count > 0 && <span className="font-semibold text-amber-800">{concept.prerequisite_gap_student_count} students may need prerequisite intervention</span>}
                          <span className="text-indigo-700">{concept.simulated_count} demo · {concept.genuine_count} genuine</span>
                        </div>
                      </li>;
                    })}
                  </ul>
                </div>

                <div>
                  <h3 className="text-sm font-semibold text-slate-900">Slides with most reports</h3>
                  <p className="mt-1 text-xs text-slate-500">Prioritize slides with repeated prerequisite gaps.</p>
                  {dashboardSummary.by_slide.length === 0 ? <p className="mt-3 rounded-xl bg-slate-50 p-4 text-sm text-slate-500">No slide-linked reports yet.</p> : (
                    <ul className="mt-3 space-y-2">
                      {dashboardSummary.by_slide.slice(0, 8).map((slide) => <li key={slide.slide_id} className="flex items-start justify-between gap-3 rounded-xl border border-slate-100 p-3">
                        <div className="min-w-0"><p className="text-sm font-medium text-slate-800">Slide {slide.slide_number}: {slide.title}</p><p className="mt-1 text-xs text-slate-500">{slide.prerequisite_gap_count} prerequisite-related · {slide.direct_confusion_count} direct</p></div>
                        <span className="shrink-0 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-bold tabular-nums text-slate-700">{slide.count}</span>
                      </li>)}
                    </ul>
                  )}
                  {dashboardSummary.top_terms.length > 0 && <div className="mt-5"><h3 className="text-sm font-semibold text-slate-900">Frequently highlighted terms</h3><div className="mt-2 flex flex-wrap gap-2">{dashboardSummary.top_terms.slice(0, 8).map((term) => <span key={term.term} className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700">{term.term} <strong className="ml-1 text-slate-900">{term.count}</strong></span>)}</div></div>}
                </div>
              </div>
            </>
          )}
        </div>
      </section>
    </div>
  );
}
