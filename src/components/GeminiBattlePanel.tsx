import { AlertTriangle, CheckCircle2, Loader2, ShieldAlert } from "lucide-react";
import { useState } from "react";
import type { PartSpec } from "../core/config";

interface ProposerOutput {
  recommendedMaterial: string;
  runnerUpCandidates: string[];
  manufacturingFeasibility: string;
  thermalMechanicalAnalysis: string;
  costWeightTradeoff: string;
  evidenceUsed: string[];
  proposedMitigations: string[];
  assumptions: string[];
  missingData: string[];
}

interface CriticOutput {
  challengedMaterial: string;
  overallAssessment: string;
  overlookedFailureModes: string[];
  manufacturingLimitations: string[];
  corrosionAndJoiningRisks: string[];
  unsupportedAssumptions: string[];
  missingEngineeringData: string[];
  suggestedAlternatives: string[];
}

interface SummaryReportOutput {
  executiveSummary: string;
  calculatedEvidenceHighlights: string[];
  aiInterpretation: string;
  assumptionsAndLimits: string[];
  missingDataForSignoff: string[];
  recommendedNextTests: string[];
  disclaimer: string;
}

export interface LiveDebateData {
  verificationId: string;
  model: string;
  roundsCompleted: number;
  computedSummary: {
    winner: string | null;
    score: number;
    pBest: number;
    massKg: number;
    costInr: number;
    deflectionMm: number;
    thermalExpansionMm: number;
    factorOfSafety: number | null;
    beta: number | null;
    pfAnalytical: number;
    pfMc: number;
    surv: number;
    stopReason: string;
  };
  proposerInitial: ProposerOutput;
  criticInitial: CriticOutput;
  proposerRevision: ProposerOutput | null;
  criticFinal: CriticOutput | null;
  summaryReport: SummaryReportOutput;
  tokenUsage: {
    proposerCalls: number;
    criticCalls: number;
    reportCalls: number;
    totalTokens: number;
    cachedSteps: number;
  };
  keySources: {
    proposer: string;
    critic: string;
    report: string;
  };
}

const ORDERED_STAGES = [
  "Validating inputs",
  "Performing calculations",
  "Consulting Proposer",
  "Consulting Critic",
  "Evaluating objections",
  "Generating recommendations",
  "Awaiting human verification",
];

interface GeminiBattlePanelProps {
  spec: PartSpec;
  nMcRuns: number;
  seed: number;
  onVerificationUpdated?: () => void;
}

export function GeminiBattlePanel({
  spec,
  nMcRuns,
  seed,
  onVerificationUpdated,
}: GeminiBattlePanelProps) {
  const [maxRounds, setMaxRounds] = useState<number>(2);
  const [bypassCache, setBypassCache] = useState<boolean>(false);
  const [running, setRunning] = useState<boolean>(false);
  const [currentStage, setCurrentStage] = useState<string>("");
  const [stageDetail, setStageDetail] = useState<string>("");
  const [completedStages, setCompletedStages] = useState<string[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [result, setResult] = useState<LiveDebateData | null>(null);
  const [reviewerName, setReviewerName] = useState<string>("");
  const [reviewerNote, setReviewerNote] = useState<string>("");
  const [reviewStatus, setReviewStatus] = useState<string>("pending_review");
  const [reviewFeedback, setReviewFeedback] = useState<string | null>(null);

  const runLiveDebate = async () => {
    setRunning(true);
    setErrorMsg(null);
    setCompletedStages([]);
    setCurrentStage("Validating inputs");
    setStageDetail("Connecting to backend Gemini debate endpoint...");
    setReviewFeedback(null);

    try {
      const resp = await fetch("/api/materials/debate/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ spec, nMcRuns, seed, maxRounds, bypassCache }),
      });

      if (!resp.ok || !resp.body) {
        const text = await resp.text();
        throw new Error(text || `Server returned HTTP ${resp.status}`);
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let activeStage = "Validating inputs";
      const finishedStages = new Set<string>();

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";

        for (const line of lines) {
          const trimmed = line.trim();
          if (!trimmed) continue;
          const ev = JSON.parse(trimmed) as {
            type: "stage" | "result" | "error";
            stage?: string;
            detail?: string;
            result?: LiveDebateData;
            error?: string;
          };
          if (ev.type === "stage" && ev.stage) {
            if (activeStage && activeStage !== ev.stage) {
              finishedStages.add(activeStage);
            }
            activeStage = ev.stage;
            setCompletedStages(Array.from(finishedStages));
            setCurrentStage(ev.stage);
            setStageDetail(ev.detail ?? "");
          } else if (ev.type === "result" && ev.result) {
            setResult(ev.result);
            setReviewStatus("pending_review");
            setCompletedStages([...ORDERED_STAGES]);
            setCurrentStage("Awaiting human verification");
            onVerificationUpdated?.();
          } else if (ev.type === "error") {
            setErrorMsg(ev.error || "Gemini debate failed.");
          }
        }
      }
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Unable to complete live Gemini debate.",
      );
    } finally {
      setRunning(false);
    }
  };

  const submitDecision = async (
    decision: "approved" | "revision_requested" | "rejected",
  ) => {
    if (!result) return;
    setReviewFeedback(null);
    const resp = await fetch(
      `/api/verifications/${encodeURIComponent(result.verificationId)}/decide`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          decision,
          reviewerName: reviewerName || "Lead Engineer",
          reviewerNote,
        }),
      },
    );
    if (!resp.ok) {
      setReviewFeedback("Failed to record human verification decision.");
      return;
    }
    setReviewStatus(decision);
    setReviewFeedback(`Recorded decision: ${decision.replace("_", " ")}.`);
    onVerificationUpdated?.();
  };

  const activeIdx = ORDERED_STAGES.indexOf(currentStage);

  return (
    <section
      aria-labelledby="gemini-debate-heading"
      className="bg-white border border-slate-200 rounded-md p-6 flex flex-col gap-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-4 pb-4 border-b border-slate-200">
        <div>
          <h2
            id="gemini-debate-heading"
            className="text-lg font-semibold text-slate-900"
          >
            Live Gemini Multi-Agent Debate
          </h2>
          <p className="text-xs text-slate-600 mt-0.5">
            Executes genuine Google Gemini API calls through the server backend: Proposer (Key 1), Critic (Key 2), and Synthesis Report (Key 4). Calculated metrics come solely from the deterministic math engine.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 min-w-0 w-full sm:w-auto">
          <label className="flex items-center gap-1.5 text-xs text-slate-700">
            <span>Rounds</span>
            <select
              value={maxRounds}
              onChange={(e) => setMaxRounds(Number(e.target.value))}
              disabled={running}
              className="h-8 px-2 border border-slate-300 rounded bg-white text-xs font-mono text-slate-900"
            >
              <option value={1}>1 (Initial only)</option>
              <option value={2}>2 (Revise + Final)</option>
            </select>
          </label>
          <label className="flex items-center gap-1.5 text-xs text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={bypassCache}
              onChange={(e) => setBypassCache(e.target.checked)}
              disabled={running}
              className="h-3.5 w-3.5 accent-blue-700"
            />
            Bypass cache
          </label>
          <button
            type="button"
            onClick={runLiveDebate}
            disabled={running}
            className="inline-flex items-center gap-2 h-9 px-4 bg-blue-700 hover:bg-blue-800 disabled:bg-slate-400 text-white text-xs font-medium rounded transition-colors whitespace-nowrap"
          >
            {running && <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />}
            {running ? "Running live debate..." : "Run live Gemini debate"}
          </button>
        </div>
      </div>

      {/* Processing stages indicator */}
      {(running || completedStages.length > 0) && (
        <div className="p-4 bg-slate-50 border border-slate-200 rounded flex flex-col gap-3">
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2">
            {ORDERED_STAGES.map((stage, idx) => {
              const isDone =
                completedStages.includes(stage) &&
                (!running || idx < activeIdx);
              const isActive = running && stage === currentStage;
              return (
                <div
                  key={stage}
                  className={`text-[11px] leading-tight py-1.5 px-2 rounded border ${
                    isActive
                      ? "bg-blue-50 border-blue-300 text-blue-900 font-semibold"
                      : isDone
                        ? "bg-emerald-50 border-emerald-200 text-emerald-900 font-medium"
                        : "bg-white border-slate-200 text-slate-500"
                  }`}
                >
                  {idx + 1}. {stage}
                </div>
              );
            })}
          </div>
          {stageDetail && (
            <p className="text-xs text-slate-600">{stageDetail}</p>
          )}
        </div>
      )}

      {/* Explicit error state — never silently substitute mock responses */}
      {errorMsg && (
        <div
          role="alert"
          className="p-4 bg-rose-50 border border-rose-200 rounded flex items-start gap-3 text-sm text-rose-900"
        >
          <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-semibold">Gemini API Error</p>
            <p className="text-xs mt-0.5">{errorMsg}</p>
          </div>
        </div>
      )}

      {/* Empty prompt state */}
      {!running && !result && !errorMsg && (
        <div className="p-5 bg-slate-50 border border-slate-200 rounded text-sm text-slate-600">
          Click <strong>Run live Gemini debate</strong> above to execute real server-side Gemini Proposer, Critic, and Synthesis Report calls grounded on the deterministic calculations shown below.
        </div>
      )}

      {/* Live Gemini Results */}
      {result && (
        <div className="flex flex-col gap-5">
          {/* Meta strip: calculated vs AI provenance */}
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-mono text-slate-600 border-b border-slate-200 pb-3">
            <span>
              Model: {result.model} · Rounds: {result.roundsCompleted} · Total tokens:{" "}
              {result.tokenUsage.totalTokens.toLocaleString()} · Cached steps:{" "}
              {result.tokenUsage.cachedSteps}
            </span>
            <span>
              Key slots: P={result.keySources.proposer}, C={result.keySources.critic}, R={result.keySources.report}
            </span>
          </div>

          {/* Deterministic calculated summary strip */}
          <div className="p-4 bg-slate-50 border border-slate-200 rounded grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-4 text-xs">
            <div>
              <p className="text-slate-500">Calculated winner</p>
              <p className="font-semibold text-slate-900 mt-0.5">
                {result.computedSummary.winner ?? "None"}
              </p>
            </div>
            <div>
              <p className="text-slate-500">Deflection (mm)</p>
              <p className="font-mono tabular-nums font-semibold text-slate-900 mt-0.5">
                {result.computedSummary.deflectionMm.toFixed(2)} mm
              </p>
            </div>
            <div>
              <p className="text-slate-500">Thermal ΔL (80 K)</p>
              <p className="font-mono tabular-nums font-semibold text-slate-900 mt-0.5">
                {result.computedSummary.thermalExpansionMm.toFixed(2)} mm
              </p>
            </div>
            <div>
              <p className="text-slate-500">Factor of safety</p>
              <p className="font-mono tabular-nums font-semibold text-slate-900 mt-0.5">
                {result.computedSummary.factorOfSafety !== null
                  ? result.computedSummary.factorOfSafety.toFixed(2)
                  : "inf"}
              </p>
            </div>
            <div>
              <p className="text-slate-500">Reliability β / Surv</p>
              <p className="font-mono tabular-nums font-semibold text-slate-900 mt-0.5">
                {result.computedSummary.beta ?? "inf"} /{" "}
                {result.computedSummary.surv.toFixed(3)}
              </p>
            </div>
            <div>
              <p className="text-slate-500">P(best) confidence</p>
              <p className="font-mono tabular-nums font-semibold text-blue-800 mt-0.5">
                {(result.computedSummary.pBest * 100).toFixed(1)}%
              </p>
            </div>
          </div>

          {/* Round 1: Proposer vs Critic */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <article className="p-4 border border-slate-200 rounded bg-white flex flex-col gap-2.5">
              <div className="flex items-baseline justify-between border-b border-blue-200 pb-2">
                <h3 className="text-sm font-semibold text-blue-800">
                  Round 1 · Gemini Proposer
                </h3>
                <span className="text-xs font-mono text-slate-500">
                  {result.proposerInitial.recommendedMaterial}
                </span>
              </div>
              <p className="text-xs text-slate-700 leading-relaxed">
                <strong>Manufacturing:</strong>{" "}
                {result.proposerInitial.manufacturingFeasibility}
              </p>
              <p className="text-xs text-slate-700 leading-relaxed">
                <strong>Thermal & Mechanical:</strong>{" "}
                {result.proposerInitial.thermalMechanicalAnalysis}
              </p>
              <p className="text-xs text-slate-700 leading-relaxed">
                <strong>Cost vs Weight:</strong>{" "}
                {result.proposerInitial.costWeightTradeoff}
              </p>
              <div className="text-xs text-slate-600">
                <strong className="text-slate-800">Evidence cited:</strong>
                <ul className="list-disc pl-4 mt-1 space-y-0.5">
                  {result.proposerInitial.evidenceUsed.map((ev, i) => (
                    <li key={i}>{ev}</li>
                  ))}
                </ul>
              </div>
            </article>

            <article className="p-4 border border-rose-200 rounded bg-rose-50/40 flex flex-col gap-2.5">
              <div className="flex items-baseline justify-between border-b border-rose-200 pb-2">
                <h3 className="text-sm font-semibold text-rose-800">
                  Round 1 · Gemini Critic
                </h3>
                <span className="text-xs font-mono text-rose-800/80">
                  Target: {result.criticInitial.challengedMaterial}
                </span>
              </div>
              <p className="text-xs text-slate-800 leading-relaxed">
                {result.criticInitial.overallAssessment}
              </p>
              <div className="text-xs text-slate-700">
                <strong className="text-slate-900">Failure modes & joining risks:</strong>
                <ul className="list-disc pl-4 mt-1 space-y-0.5">
                  {[
                    ...result.criticInitial.overlookedFailureModes,
                    ...result.criticInitial.corrosionAndJoiningRisks,
                  ]
                    .slice(0, 6)
                    .map((item, i) => (
                      <li key={i}>{item}</li>
                    ))}
                </ul>
              </div>
              <div className="text-xs text-slate-700">
                <strong className="text-slate-900">Missing engineering data:</strong>
                <ul className="list-disc pl-4 mt-1 space-y-0.5">
                  {result.criticInitial.missingEngineeringData.map((m, i) => (
                    <li key={i}>{m}</li>
                  ))}
                </ul>
              </div>
            </article>
          </div>

          {/* Round 2 Revision & Final Critique */}
          {result.proposerRevision && result.criticFinal && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              <article className="p-4 border border-slate-200 rounded bg-slate-50 flex flex-col gap-2">
                <h3 className="text-sm font-semibold text-blue-800 border-b border-blue-200 pb-1.5">
                  Round 2 · Proposer Revision ({result.proposerRevision.recommendedMaterial})
                </h3>
                <p className="text-xs text-slate-700 leading-relaxed">
                  {result.proposerRevision.thermalMechanicalAnalysis}
                </p>
                <div className="text-xs text-slate-700">
                  <strong>Proposed mitigations:</strong>
                  <ul className="list-disc pl-4 mt-1 space-y-0.5">
                    {result.proposerRevision.proposedMitigations.map((m, i) => (
                      <li key={i}>{m}</li>
                    ))}
                  </ul>
                </div>
              </article>

              <article className="p-4 border border-rose-200 rounded bg-rose-50/30 flex flex-col gap-2">
                <h3 className="text-sm font-semibold text-rose-800 border-b border-rose-200 pb-1.5">
                  Round 2 · Critic Final Evaluation
                </h3>
                <p className="text-xs text-slate-800 leading-relaxed">
                  {result.criticFinal.overallAssessment}
                </p>
                <div className="text-xs text-slate-700">
                  <strong>Suggested alternatives:</strong>{" "}
                  {result.criticFinal.suggestedAlternatives.join(", ") || "None"}
                </div>
              </article>
            </div>
          )}

          {/* Evidence-based summary report */}
          <div className="p-5 border border-slate-200 rounded bg-white flex flex-col gap-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="text-sm font-semibold text-slate-900">
                Gemini Synthesis Summary (AI Interpretation vs Calculated Evidence)
              </h3>
              <span className="text-[11px] font-mono text-slate-500">
                Verification ID: {result.verificationId}
              </span>
            </div>
            <p className="text-sm text-slate-800 leading-relaxed">
              {result.summaryReport.executiveSummary}
            </p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs pt-2 border-t border-slate-100">
              <div>
                <p className="font-semibold text-slate-900 mb-1">
                  Calculated Evidence Highlights
                </p>
                <ul className="list-disc pl-4 space-y-1 text-slate-700">
                  {result.summaryReport.calculatedEvidenceHighlights.map((h, i) => (
                    <li key={i}>{h}</li>
                  ))}
                </ul>
              </div>
              <div>
                <p className="font-semibold text-slate-900 mb-1">
                  AI Interpretation
                </p>
                <p className="text-slate-700 leading-relaxed">
                  {result.summaryReport.aiInterpretation}
                </p>
              </div>
              <div>
                <p className="font-semibold text-slate-900 mb-1">
                  Assumptions & Limits
                </p>
                <ul className="list-disc pl-4 space-y-1 text-slate-600">
                  {result.summaryReport.assumptionsAndLimits.map((a, i) => (
                    <li key={i}>{a}</li>
                  ))}
                </ul>
              </div>
              <div>
                <p className="font-semibold text-slate-900 mb-1">
                  Missing Data & Recommended Physical Tests
                </p>
                <ul className="list-disc pl-4 space-y-1 text-slate-600">
                  {[
                    ...result.summaryReport.missingDataForSignoff,
                    ...result.summaryReport.recommendedNextTests,
                  ]
                    .slice(0, 6)
                    .map((t, i) => (
                      <li key={i}>{t}</li>
                    ))}
                </ul>
              </div>
            </div>
            <p className="text-[11px] text-amber-900 bg-amber-50 border border-amber-200 rounded px-3 py-2 flex items-center gap-2">
              <ShieldAlert className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
              {result.summaryReport.disclaimer}
            </p>
          </div>

          {/* Human verification sign-off */}
          <div className="p-4 border border-slate-200 rounded bg-slate-50 flex flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-semibold text-slate-900">
                Human Engineering Verification Gate
              </h3>
              <span className="text-xs font-mono text-slate-600">
                Status: {reviewStatus.replace("_", " ")}
              </span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <input
                type="text"
                placeholder="Reviewer name / role"
                value={reviewerName}
                onChange={(e) => setReviewerName(e.target.value)}
                className="h-9 px-3 bg-white border border-slate-300 rounded text-xs text-slate-900"
              />
              <input
                type="text"
                placeholder="Verification note or required physical test..."
                value={reviewerNote}
                onChange={(e) => setReviewerNote(e.target.value)}
                className="h-9 px-3 bg-white border border-slate-300 rounded text-xs text-slate-900"
              />
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => submitDecision("approved")}
                className="h-8 px-3 bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-medium rounded"
              >
                Approve for physical testing
              </button>
              <button
                type="button"
                onClick={() => submitDecision("revision_requested")}
                className="h-8 px-3 bg-amber-600 hover:bg-amber-700 text-white text-xs font-medium rounded"
              >
                Request revision
              </button>
              <button
                type="button"
                onClick={() => submitDecision("rejected")}
                className="h-8 px-3 bg-rose-700 hover:bg-rose-800 text-white text-xs font-medium rounded"
              >
                Reject candidate
              </button>
              {reviewFeedback && (
                <span className="inline-flex items-center gap-1 text-xs text-emerald-800 ml-2">
                  <CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />
                  {reviewFeedback}
                </span>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
