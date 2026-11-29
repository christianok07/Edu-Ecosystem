import {
  ArrowLeft,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  Highlighter,
  Home,
  LoaderCircle,
  Sparkles,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { apiClient, ApiError } from "../api/client";
import { AITutorPanel } from "../components/slides/AITutorPanel";
import { SlideMarkdown } from "../components/slides/SlideMarkdown";
import { useAppContext } from "../state/AppContext";
import type { Slide } from "../types/api";

const CONCEPT_TITLES: Record<string, string> = {
  prob_basics: "Probability Basics",
  pdf: "Probability Density Function (PDF)",
  cdf: "Cumulative Distribution Function (CDF)",
  expected_value: "Expected Value",
  variance: "Variance",
};

function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError) return error.detail;
  return error instanceof Error ? error.message : fallback;
}

export function SlideStudyPage() {
  const { slideId } = useParams<{ slideId: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { selectedUser, conceptGraph } = useAppContext();
  const [slides, setSlides] = useState<Slide[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedText, setSelectedText] = useState("");
  const [tutorQuery, setTutorQuery] = useState("");
  const [tutorResult, setTutorResult] = useState<Awaited<ReturnType<typeof apiClient.submitConfusion>> | null>(null);
  const [tutorResultKey, setTutorResultKey] = useState<string | null>(null);
  const [tutorLoading, setTutorLoading] = useState(false);
  const [tutorLoadingKey, setTutorLoadingKey] = useState<string | null>(null);
  const [tutorError, setTutorError] = useState<string | null>(null);
  const [tutorErrorKey, setTutorErrorKey] = useState<string | null>(null);
  const contentRef = useRef<HTMLElement>(null);
  const requestNumber = useRef(0);
  const tutorRequestNumber = useRef(0);

  useEffect(() => {
    let active = true;
    const requestId = ++requestNumber.current;
    setIsLoading(true);
    setError(null);

    apiClient
      .getSlides()
      .then((data) => {
        if (!active || requestId !== requestNumber.current) return;
        setSlides(data);
      })
      .catch((reason: unknown) => {
        if (!active || requestId !== requestNumber.current) return;
        setError(errorMessage(reason, "Could not load the lecture slides."));
      })
      .finally(() => {
        if (active && requestId === requestNumber.current) setIsLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const slideFromUrl = slideId ? slides.find((slide) => slide.id === Number(slideId)) : null;
  const conceptFromQuery = searchParams.get("concept_id");
  const initialSlide = slides.find((slide) => slide.concept_id === conceptFromQuery);
  const currentSlide = slideFromUrl ?? initialSlide ?? slides[0] ?? null;
  const currentIndex = currentSlide
    ? slides.findIndex((slide) => slide.id === currentSlide.id)
    : -1;
  const conceptTitleById = useMemo(
    () => new Map([
      ...Object.entries(CONCEPT_TITLES),
      ...(conceptGraph?.nodes.map((node) => [node.id, node.title] as const) ?? []),
    ]),
    [conceptGraph]
  );
  const conceptTitle = currentSlide
    ? conceptTitleById.get(currentSlide.concept_id) ??
      CONCEPT_TITLES[currentSlide.concept_id] ??
      currentSlide.concept_id
    : "";
  const tutorContextKey = `${selectedUser?.id ?? "no-user"}:${currentSlide?.id ?? "no-slide"}:${tutorQuery}`;
  const currentTutorContextKey = useRef(tutorContextKey);
  currentTutorContextKey.current = tutorContextKey;
  const visibleTutorResult = tutorResultKey === tutorContextKey ? tutorResult : null;
  const visibleTutorError = tutorErrorKey === tutorContextKey ? tutorError : null;
  const visibleTutorLoading = tutorLoading && tutorLoadingKey === tutorContextKey;

  const goToSlide = useCallback(
    (slide: Slide) => {
      setSelectedText("");
      setTutorQuery("");
      navigate(`/slides/${slide.id}`);
    },
    [navigate]
  );

  useEffect(() => {
    if (isLoading || error || slideId || !currentSlide) return;
    navigate(`/slides/${currentSlide.id}`, { replace: true });
  }, [currentSlide, error, isLoading, navigate, slideId]);

  useEffect(() => {
    setSelectedText("");
    setTutorQuery("");
  }, [currentSlide?.id]);

  useEffect(() => {
    const invalidationId = ++tutorRequestNumber.current;
    setTutorResult(null);
    setTutorResultKey(null);
    setTutorLoading(false);
    setTutorLoadingKey(null);
    setTutorError(null);
    setTutorErrorKey(null);
    return () => {
      if (tutorRequestNumber.current === invalidationId) {
        tutorRequestNumber.current += 1;
      }
    };
  }, [tutorContextKey]);

  const captureSelection = useCallback(() => {
    const selection = window.getSelection();
    if (!selection || selection.isCollapsed || !selection.rangeCount) return;
    const range = selection.getRangeAt(0);
    if (!contentRef.current?.contains(range.commonAncestorContainer)) return;
    const text = selection.toString().trim();
    if (text) {
      setSelectedText(text);
      setTutorQuery(text);
    }
  }, []);

  const clearSelection = useCallback(() => {
    setSelectedText("");
    setTutorQuery("");
    window.getSelection()?.removeAllRanges();
  }, []);

  const requestTutorHelp = useCallback(async () => {
    if (!currentSlide || !tutorQuery.trim() || selectedUser?.role !== "student") return;
    const requestId = ++tutorRequestNumber.current;
    const requestKey = tutorContextKey;
    setTutorResult(null);
    setTutorResultKey(null);
    setTutorError(null);
    setTutorErrorKey(null);
    setTutorLoading(true);
    setTutorLoadingKey(requestKey);
    try {
      const result = await apiClient.submitConfusion({
        user_id: selectedUser.id,
        slide_id: currentSlide.id,
        concept_id: currentSlide.concept_id,
        highlighted_term: tutorQuery.trim(),
      });
      if (
        requestId !== tutorRequestNumber.current ||
        requestKey !== currentTutorContextKey.current
      ) return;
      setTutorResult(result);
      setTutorResultKey(requestKey);
    } catch (reason: unknown) {
      if (
        requestId !== tutorRequestNumber.current ||
        requestKey !== currentTutorContextKey.current
      ) return;
      setTutorError(errorMessage(reason, "Could not send the help request."));
      setTutorErrorKey(requestKey);
    } finally {
      if (requestId === tutorRequestNumber.current) {
        setTutorLoading(false);
        setTutorLoadingKey(null);
      }
    }
  }, [currentSlide, selectedUser, tutorContextKey, tutorQuery]);

  const previousSlide = currentIndex > 0 ? slides[currentIndex - 1] : null;
  const nextSlide = currentIndex >= 0 ? slides[currentIndex + 1] : null;
  const isInvalidSlide = Boolean(slideId && !isLoading && slides.length && !slideFromUrl);
  const canRequestTutorHelp = Boolean(
    tutorQuery.trim() && currentSlide && selectedUser?.role === "student"
  );

  if (isLoading) {
    return (
      <div className="flex min-h-80 items-center justify-center rounded-2xl border border-slate-200 bg-white text-sm font-medium text-slate-600">
        <LoaderCircle aria-hidden="true" className="mr-2 h-5 w-5 animate-spin text-indigo-600" />
        Loading lecture slides...
      </div>
    );
  }

  if (error) {
    return (
      <section className="rounded-2xl border border-rose-200 bg-white p-6 shadow-sm">
        <h1 className="text-lg font-semibold text-slate-900">Slides could not be loaded</h1>
        <p className="mt-2 text-sm text-rose-700">{error}</p>
        <button
          className="mt-4 rounded-lg bg-indigo-700 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-800"
          onClick={() => window.location.reload()}
          type="button"
        >
          Try again
        </button>
      </section>
    );
  }

  if (slides.length === 0) {
    return (
      <section className="rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm">
        <BookOpen aria-hidden="true" className="mx-auto h-8 w-8 text-slate-400" />
        <h1 className="mt-3 text-lg font-semibold text-slate-900">No lecture slides yet</h1>
        <p className="mt-1 text-sm text-slate-600">Slides will appear here when module material is available.</p>
        <Link className="mt-5 inline-flex items-center gap-2 text-sm font-semibold text-indigo-700 hover:text-indigo-900" to="/learn">
          <Home aria-hidden="true" className="h-4 w-4" /> Back to dashboard
        </Link>
      </section>
    );
  }

  if (isInvalidSlide || !currentSlide) {
    return (
      <section className="rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm">
        <CircleHelp aria-hidden="true" className="mx-auto h-8 w-8 text-amber-500" />
        <h1 className="mt-3 text-lg font-semibold text-slate-900">Slide not found</h1>
        <p className="mt-1 text-sm text-slate-600">That slide number is not in the current lecture.</p>
        <Link className="mt-5 inline-flex items-center gap-2 text-sm font-semibold text-indigo-700 hover:text-indigo-900" to="/slides">
          <ArrowLeft aria-hidden="true" className="h-4 w-4" /> Open the lecture
        </Link>
      </section>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-sm font-semibold text-indigo-700">Probability &amp; Statistics</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950 sm:text-3xl">Lecture slides</h1>
          <p className="mt-1 text-sm text-slate-500">
            {selectedUser?.role === "student" ? `Studying as ${selectedUser.name}` : "Module learning material"}
          </p>
        </div>
        <Link
          className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-semibold text-slate-700 shadow-sm transition-colors hover:border-indigo-200 hover:bg-indigo-50 hover:text-indigo-800"
          to="/learn"
        >
          <Home aria-hidden="true" className="h-4 w-4" /> Student dashboard
        </Link>
      </div>

      <div className="grid items-start gap-5 lg:grid-cols-[250px_minmax(0,1fr)_330px]">
        <aside className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="px-4 py-3.5">
            <span>
              <span className="block text-sm font-semibold text-slate-900">Lecture outline</span>
              <span className="mt-0.5 block text-xs text-slate-500">{slides.length} slides</span>
            </span>
          </div>
          <nav aria-label="Lecture slide outline" className="max-h-[45vh] space-y-1 overflow-y-auto border-t border-slate-100 p-2 lg:max-h-[65vh]">
            {slides.map((slide) => {
              const active = slide.id === currentSlide.id;
              return (
                <button
                  aria-current={active ? "page" : undefined}
                  className={`w-full rounded-xl px-3 py-3 text-left transition-colors ${active ? "bg-indigo-50 ring-1 ring-inset ring-indigo-200" : "hover:bg-slate-50"}`}
                  key={slide.id}
                  onClick={() => goToSlide(slide)}
                  type="button"
                >
                  <span className="flex items-start gap-3">
                    <span className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-xs font-bold tabular-nums ${active ? "bg-indigo-700 text-white" : "bg-slate-100 text-slate-600"}`}>
                      {slide.slide_number}
                    </span>
                    <span className="min-w-0">
                      <span className={`block text-sm font-semibold leading-5 ${active ? "text-indigo-900" : "text-slate-800"}`}>{slide.title}</span>
                      <span className="mt-1 block truncate text-xs text-slate-500">
                        {conceptTitleById.get(slide.concept_id) ?? CONCEPT_TITLES[slide.concept_id] ?? slide.concept_id}
                      </span>
                    </span>
                  </span>
                </button>
              );
            })}
          </nav>
        </aside>

        <main className="min-w-0 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="border-b border-slate-100 bg-gradient-to-r from-white to-indigo-50/50 px-5 py-5 sm:px-8 sm:py-7">
            <div className="flex flex-wrap items-center gap-2 text-xs font-semibold uppercase tracking-[0.12em] text-indigo-700">
              <span>Slide {currentSlide.slide_number}</span>
              <span aria-hidden="true" className="text-slate-300">/</span>
              <span>{conceptTitle}</span>
            </div>
            <h2 className="mt-3 text-2xl font-semibold leading-tight tracking-tight text-slate-950 sm:text-3xl">{currentSlide.title}</h2>
            {currentSlide.document_name && currentSlide.page_number !== undefined && (
              <p className="mt-2 text-xs font-medium text-slate-500">
                Source: {currentSlide.document_name} · PDF page {currentSlide.page_number}
              </p>
            )}
          </div>

          <section
            aria-label="Lecture slide content"
            className="px-5 py-6 sm:px-8 sm:py-8"
            onKeyUp={captureSelection}
            onMouseUp={captureSelection}
            ref={contentRef}
          >
            <SlideMarkdown content={currentSlide.content_md} />

            <div className="mt-8 border-t border-slate-100 pt-5">
              <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Key terms</p>
              <div className="mt-3 flex flex-wrap gap-2">
                {currentSlide.key_terms.map((term) => {
                  const active = selectedText.toLocaleLowerCase() === term.toLocaleLowerCase();
                  return (
                    <button
                      aria-pressed={active}
                      className={`rounded-full border px-3 py-1.5 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 ${active ? "border-amber-300 bg-amber-100 text-amber-950" : "border-slate-200 bg-slate-50 text-slate-700 hover:border-indigo-200 hover:bg-indigo-50 hover:text-indigo-800"}`}
                      key={term}
                      onClick={() => {
                        setSelectedText(term);
                        setTutorQuery(term);
                      }}
                      type="button"
                    >
                      {term}
                    </button>
                  );
                })}
              </div>
            </div>

            {selectedText && (
              <div className="sticky bottom-3 z-10 mt-6 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-300 bg-amber-50 p-3 shadow-lg shadow-slate-900/10 sm:p-4">
                <div className="flex min-w-0 items-center gap-2.5">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-amber-100 text-amber-800">
                    <Highlighter aria-hidden="true" className="h-4 w-4" />
                  </span>
                  <span className="min-w-0">
                    <span className="block text-xs font-medium text-amber-800">Selected for help</span>
                    <span className="block break-words text-sm font-semibold text-amber-950">{selectedText}</span>
                  </span>
                </div>
                <button
                  aria-label="Clear selected text"
                  className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-amber-300 bg-white px-3 text-sm font-semibold text-amber-900 transition-colors hover:bg-amber-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-700"
                  onClick={clearSelection}
                  type="button"
                >
                  <X aria-hidden="true" className="h-4 w-4" /> Clear
                </button>
              </div>
            )}
          </section>

          <footer className="flex items-center justify-between border-t border-slate-100 bg-slate-50/70 px-4 py-3 sm:px-6">
            <button
              className="inline-flex min-h-10 items-center gap-2 rounded-lg px-3 text-sm font-semibold text-slate-700 transition-colors hover:bg-white hover:text-indigo-800 disabled:cursor-not-allowed disabled:text-slate-300"
              disabled={!previousSlide}
              onClick={() => previousSlide && goToSlide(previousSlide)}
              type="button"
            >
              <ChevronLeft aria-hidden="true" className="h-4 w-4" /> Previous
            </button>
            <span className="text-xs font-medium tabular-nums text-slate-500">{currentIndex + 1} of {slides.length}</span>
            <button
              className="inline-flex min-h-10 items-center gap-2 rounded-lg px-3 text-sm font-semibold text-slate-700 transition-colors hover:bg-white hover:text-indigo-800 disabled:cursor-not-allowed disabled:text-slate-300"
              disabled={!nextSlide}
              onClick={() => nextSlide && goToSlide(nextSlide)}
              type="button"
            >
              Next <ChevronRight aria-hidden="true" className="h-4 w-4" />
            </button>
          </footer>
        </main>

        <aside className="space-y-4 lg:sticky lg:top-40 lg:max-h-[calc(100vh-11rem)] lg:overflow-y-auto lg:pb-2">
          <section className="rounded-2xl border border-indigo-100 bg-indigo-50/70 p-5">
            <div className="flex items-start gap-3">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white text-indigo-700 shadow-sm">
                <Sparkles aria-hidden="true" className="h-5 w-5" />
              </span>
              <div>
                <h2 className="text-sm font-semibold text-slate-900">Ask the AI Tutor</h2>
                <p className="mt-1 text-xs leading-5 text-slate-600">Select a phrase in the slide or choose one of its key terms. Nothing is sent until you ask.</p>
              </div>
            </div>
            {selectedText ? (
              <div className="mt-4 rounded-xl border border-indigo-100 bg-white p-3">
                <p className="text-xs font-medium text-slate-500">Selected from this slide</p>
                <p className="mt-1 break-words text-sm font-semibold text-slate-900">{selectedText}</p>
              </div>
            ) : (
              <div className="mt-4 rounded-xl border border-dashed border-indigo-200 bg-white/70 p-3 text-xs leading-5 text-slate-500">
                No slide text selected. Enter any term or question below.
              </div>
            )}
            <label className="mt-4 block text-xs font-semibold text-slate-700" htmlFor="tutor-query">
              Term or question
            </label>
            <textarea
              autoComplete="off"
              className="mt-1.5 min-h-20 w-full resize-y rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm leading-5 text-slate-900 outline-none transition focus:border-indigo-400 focus:ring-2 focus:ring-indigo-100 disabled:bg-slate-50"
              id="tutor-query"
              maxLength={500}
              onChange={(event) => setTutorQuery(event.target.value)}
              placeholder="e.g. Bernoulli variable, or ‘How does its expected value work?’"
              value={tutorQuery}
            />
            <p className="mt-1 text-[11px] leading-4 text-slate-500">
              You can edit the selection or ask a full question. Up to 500 characters.
            </p>
            {currentSlide && tutorQuery.trim() && (
              <p className="mt-2 font-mono text-[11px] leading-5 text-slate-500">
                {`slide_id: ${currentSlide.id}`}<br />
                {`concept_id: ${currentSlide.concept_id}`}<br />
                {`highlighted_term: ${tutorQuery.trim()}`}
              </p>
            )}
            <button
              className="mt-4 inline-flex min-h-10 w-full items-center justify-center gap-2 rounded-lg bg-indigo-700 px-3 py-2 text-sm font-semibold text-white transition-colors hover:bg-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300"
              disabled={!canRequestTutorHelp || visibleTutorLoading}
              onClick={() => void requestTutorHelp()}
              type="button"
            >
              {visibleTutorLoading ? (
                <LoaderCircle aria-hidden="true" className="h-4 w-4 animate-spin" />
              ) : (
                <CircleHelp aria-hidden="true" className="h-4 w-4" />
              )}
              {visibleTutorLoading ? "Asking the tutor…" : "Get Help With This Concept"}
            </button>
            <p className="mt-2 text-center text-[11px] text-slate-500">
              {selectedUser?.role === "student" ? `Requesting support as ${selectedUser.name}.` : "Choose a student persona to request personal support."}
            </p>
          </section>

          <AITutorPanel
            conceptTitleById={conceptTitleById}
            error={visibleTutorError}
            loading={visibleTutorLoading}
            onRetry={() => void requestTutorHelp()}
            result={visibleTutorResult}
          />

          <div className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs leading-5 text-slate-500">
            Select text by dragging across the lecture material. Your selection stays local to this page.
          </div>
        </aside>
      </div>
    </div>
  );
}
