import type { PartSpec } from "../src/core/config.ts";
import { CRITIC_RULES, MATERIALS } from "../src/core/data.ts";
import { runMatDuel } from "../src/core/engine.ts";
import { addVerificationRecord, getStore } from "./db.ts";
import { callGeminiStructured } from "./geminiClient.ts";

export interface ProposerOutput {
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

export interface CriticOutput {
  challengedMaterial: string;
  overallAssessment: string;
  overlookedFailureModes: string[];
  manufacturingLimitations: string[];
  corrosionAndJoiningRisks: string[];
  unsupportedAssumptions: string[];
  missingEngineeringData: string[];
  suggestedAlternatives: string[];
}

export interface SummaryReportOutput {
  executiveSummary: string;
  calculatedEvidenceHighlights: string[];
  aiInterpretation: string;
  assumptionsAndLimits: string[];
  missingDataForSignoff: string[];
  recommendedNextTests: string[];
  disclaimer: string;
}

export interface DebateStageEvent {
  type: "stage" | "result" | "error";
  stage?: string;
  detail?: string;
  result?: LiveDebateResult;
  error?: string;
  code?: string;
}

export interface LiveDebateResult {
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
  candidatesDigest: Array<{
    name: string;
    massKg: number;
    costInr: number;
    thicknessMm: number;
    deflectionMm: number;
    thermalExpansionMm: number;
    factorOfSafety: number | null;
    beta: number | null;
    pfAnalytical: number;
    surv: number;
    score: number;
    pBest: number;
    rejected: boolean;
    mainRisk: string;
  }>;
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

const PROPOSER_SCHEMA: Record<string, unknown> = {
  type: "object",
  properties: {
    recommendedMaterial: { type: "string" },
    runnerUpCandidates: { type: "array", items: { type: "string" } },
    manufacturingFeasibility: { type: "string" },
    thermalMechanicalAnalysis: { type: "string" },
    costWeightTradeoff: { type: "string" },
    evidenceUsed: { type: "array", items: { type: "string" } },
    proposedMitigations: { type: "array", items: { type: "string" } },
    assumptions: { type: "array", items: { type: "string" } },
    missingData: { type: "array", items: { type: "string" } },
  },
  required: [
    "recommendedMaterial",
    "runnerUpCandidates",
    "manufacturingFeasibility",
    "thermalMechanicalAnalysis",
    "costWeightTradeoff",
    "evidenceUsed",
    "proposedMitigations",
    "assumptions",
    "missingData",
  ],
};

const CRITIC_SCHEMA: Record<string, unknown> = {
  type: "object",
  properties: {
    challengedMaterial: { type: "string" },
    overallAssessment: { type: "string" },
    overlookedFailureModes: { type: "array", items: { type: "string" } },
    manufacturingLimitations: { type: "array", items: { type: "string" } },
    corrosionAndJoiningRisks: { type: "array", items: { type: "string" } },
    unsupportedAssumptions: { type: "array", items: { type: "string" } },
    missingEngineeringData: { type: "array", items: { type: "string" } },
    suggestedAlternatives: { type: "array", items: { type: "string" } },
  },
  required: [
    "challengedMaterial",
    "overallAssessment",
    "overlookedFailureModes",
    "manufacturingLimitations",
    "corrosionAndJoiningRisks",
    "unsupportedAssumptions",
    "missingEngineeringData",
    "suggestedAlternatives",
  ],
};

const SUMMARY_SCHEMA: Record<string, unknown> = {
  type: "object",
  properties: {
    executiveSummary: { type: "string" },
    calculatedEvidenceHighlights: { type: "array", items: { type: "string" } },
    aiInterpretation: { type: "string" },
    assumptionsAndLimits: { type: "array", items: { type: "string" } },
    missingDataForSignoff: { type: "array", items: { type: "string" } },
    recommendedNextTests: { type: "array", items: { type: "string" } },
    disclaimer: { type: "string" },
  },
  required: [
    "executiveSummary",
    "calculatedEvidenceHighlights",
    "aiInterpretation",
    "assumptionsAndLimits",
    "missingDataForSignoff",
    "recommendedNextTests",
    "disclaimer",
  ],
};

export async function runLiveMaterialDebate(
  spec: PartSpec,
  options: {
    nMcRuns: number;
    seed: number;
    maxRounds?: number;
    bypassCache?: boolean;
  },
  emit: (event: DebateStageEvent) => void,
): Promise<LiveDebateResult> {
  emit({
    type: "stage",
    stage: "Validating inputs",
    detail: `Checking dimensions, loads, constraints, and priority weights for ${spec.partType}.`,
  });

  emit({
    type: "stage",
    stage: "Performing calculations",
    detail: `Running deterministic plate bending, thermal expansion, reliability, and ${options.nMcRuns.toLocaleString()}-trial Monte Carlo engine.`,
  });

  const det = runMatDuel(MATERIALS, CRITIC_RULES, spec, {
    useCritic: true,
    nMcRuns: options.nMcRuns,
    seed: options.seed,
  });

  const candidatesDigest = det.evaluations.map((e) => ({
    name: e.material.name,
    massKg: Number(e.massKg.toFixed(2)),
    costInr: Math.round(e.cost.totalCostInr),
    thicknessMm: Number(e.thicknessMm.toFixed(2)),
    deflectionMm: Number(e.deflectionMm.toFixed(2)),
    thermalExpansionMm: Number(e.thermalExpansionMm.toFixed(2)),
    factorOfSafety: Number.isFinite(e.factorOfSafety)
      ? Number(e.factorOfSafety.toFixed(2))
      : null,
    beta: Number.isFinite(e.reliability.beta)
      ? Number(e.reliability.beta.toFixed(2))
      : null,
    pfAnalytical: Number(e.reliability.pfAnalytical.toExponential(3)),
    surv: Number(e.surv.toFixed(3)),
    score: Number(e.score.toFixed(3)),
    pBest: Number(e.pBest.toFixed(3)),
    rejected: e.rejected,
    mainRisk: e.mainRisk,
  }));

  const store = getStore();
  const maxRounds = Math.max(
    1,
    Math.min(2, options.maxRounds ?? store.budget.maxDebateRounds ?? 2),
  );

  const calcBlock = JSON.stringify(
    {
      spec,
      deterministicWinner: det.winner?.material.name ?? "None feasible",
      stopReason: det.stopReason,
      candidates: candidatesDigest,
      note: "All material properties and costs are textbook PLACEHOLDER values.",
    },
    null,
    2,
  );

  let totalTokens = 0;
  let cachedSteps = 0;
  let proposerCalls = 0;
  let criticCalls = 0;
  let reportCalls = 0;

  // Step 4: Gemini Proposer (Initial)
  emit({
    type: "stage",
    stage: "Consulting Proposer",
    detail: "Gemini Proposer Agent evaluating mechanical, thermal, manufacturing, and cost trade-offs.",
  });

  const proposerRes1 = await callGeminiStructured<ProposerOutput>({
    role: "proposer",
    thinkingLevel: "low",
    bypassCache: options.bypassCache,
    systemInstruction:
      "You are the MatDuel Proposer Agent (materials engineer). Recommend the best feasible candidate from ONLY the supplied deterministic calculation table. NEVER invent numerical material properties, test results, certifications, or simulations. Clearly cite exact computed values, list assumptions, and flag missing engineering data. Keep each field concise and concrete.",
    prompt: `Part specification and deterministic engineering calculations:\n${calcBlock}\n\nProvide your structured opening material recommendation.`,
    schema: PROPOSER_SCHEMA,
    cachePayload: { step: "proposer_r1", spec, seed: options.seed, nMcRuns: options.nMcRuns, candidatesDigest },
  });
  proposerCalls++;
  totalTokens += proposerRes1.usage.totalTokens;
  if (proposerRes1.cached) cachedSteps++;

  // Step 5: Gemini Critic (Initial)
  emit({
    type: "stage",
    stage: "Consulting Critic",
    detail: "Gemini Critic Agent independently attacking assumptions, failure modes, and joining risks.",
  });

  const criticRes1 = await callGeminiStructured<CriticOutput>({
    role: "critic",
    thinkingLevel: "low",
    bypassCache: options.bypassCache,
    systemInstruction:
      "You are the independent MatDuel Critic Agent (adversarial materials & reliability reviewer). Independently critique the Proposer's recommendation using ONLY the supplied calculations and established automotive failure mechanisms. Identify overlooked failure modes, manufacturing limits, corrosion/joining risks, unsupported assumptions, missing data, and viable alternatives. NEVER invent numbers or certify safety. Be concise.",
    prompt: `Part specification and deterministic calculations:\n${calcBlock}\n\nProposer's initial recommendation:\n${JSON.stringify(proposerRes1.data)}\n\nPerform your independent critical evaluation.`,
    schema: CRITIC_SCHEMA,
    cachePayload: { step: "critic_r1", spec, proposer: proposerRes1.data, candidatesDigest },
  });
  criticCalls++;
  totalTokens += criticRes1.usage.totalTokens;
  if (criticRes1.cached) cachedSteps++;

  let proposerRevision: ProposerOutput | null = null;
  let criticFinal: CriticOutput | null = null;

  if (maxRounds >= 2) {
    emit({
      type: "stage",
      stage: "Evaluating objections",
      detail: "Proposer revising recommendation in response to Critic objections, followed by final Critic review.",
    });

    const proposerRes2 = await callGeminiStructured<ProposerOutput>({
      role: "proposer",
      thinkingLevel: "low",
      bypassCache: options.bypassCache,
      systemInstruction:
        "You are the MatDuel Proposer Agent delivering Round 2 revision. Directly address every substantive Critic objection, propose concrete joining/coating/process mitigations, or switch to a better feasible material if justified by the deterministic table. NEVER invent numerical properties or certifications. Keep every field concise.",
      prompt: `Calculations:\n${calcBlock}\n\nYour Round 1 recommendation:\n${JSON.stringify(proposerRes1.data)}\n\nCritic's objections:\n${JSON.stringify(criticRes1.data)}\n\nRevise your recommendation.`,
      schema: PROPOSER_SCHEMA,
      cachePayload: { step: "proposer_r2", spec, critic: criticRes1.data, candidatesDigest },
    });
    proposerCalls++;
    totalTokens += proposerRes2.usage.totalTokens;
    if (proposerRes2.cached) cachedSteps++;
    proposerRevision = proposerRes2.data;

    const criticRes2 = await callGeminiStructured<CriticOutput>({
      role: "critic",
      thinkingLevel: "low",
      bypassCache: options.bypassCache,
      systemInstruction:
        "You are the MatDuel Critic Agent performing the final Round 2 review of the revised proposal. Confirm which risks remain unresolved, list missing physical test data required before human sign-off, and state whether the candidate is suitable only for pre-screening. NEVER invent numbers or certify safety. Be concise.",
      prompt: `Calculations:\n${calcBlock}\n\nRevised proposal:\n${JSON.stringify(proposerRevision)}\n\nDeliver your final evaluation.`,
      schema: CRITIC_SCHEMA,
      cachePayload: { step: "critic_r2", spec, revised: proposerRevision, candidatesDigest },
    });
    criticCalls++;
    totalTokens += criticRes2.usage.totalTokens;
    if (criticRes2.cached) cachedSteps++;
    criticFinal = criticRes2.data;
  }

  emit({
    type: "stage",
    stage: "Generating recommendations",
    detail: "Gemini Report Agent synthesizing evidence-based summary separating calculations from AI interpretation.",
  });

  const summaryRes = await callGeminiStructured<SummaryReportOutput>({
    role: "safety_report",
    thinkingLevel: "low",
    bypassCache: options.bypassCache,
    systemInstruction:
      "You are the MatDuel Report Synthesis Agent. Produce a concise, audit-ready engineering pre-screening summary. Explicitly distinguish deterministic calculated outputs, AI interpretations, assumptions, and missing physical test data. Include a clear disclaimer that this is NOT a safety certification and requires human engineering verification. NEVER invent numbers.",
    prompt: `Deterministic calculations:\n${calcBlock}\n\nProposer final:\n${JSON.stringify(proposerRevision ?? proposerRes1.data)}\n\nCritic final:\n${JSON.stringify(criticFinal ?? criticRes1.data)}\n\nGenerate the final structured screening summary.`,
    schema: SUMMARY_SCHEMA,
    cachePayload: {
      step: "report_summary",
      spec,
      proposer: proposerRevision ?? proposerRes1.data,
      critic: criticFinal ?? criticRes1.data,
      candidatesDigest,
    },
  });
  reportCalls++;
  totalTokens += summaryRes.usage.totalTokens;
  if (summaryRes.cached) cachedSteps++;

  const winner = det.winner;
  const verRecord = addVerificationRecord({
    module: "materials",
    title: `${spec.partType} — ${winner ? winner.material.name : "No feasible winner"}`,
    summary: summaryRes.data.executiveSummary,
    payloadPreview: `mass=${winner ? winner.massKg.toFixed(1) : "—"} kg, cost=INR ${winner ? Math.round(winner.cost.totalCostInr).toLocaleString() : "—"}, P(best)=${winner ? (winner.pBest * 100).toFixed(1) : "0.0"}%`,
  });

  emit({
    type: "stage",
    stage: "Awaiting human verification",
    detail: "Debate complete and logged in the Human Verification Queue for engineer sign-off.",
  });

  const result: LiveDebateResult = {
    verificationId: verRecord.id,
    model: summaryRes.model,
    roundsCompleted: maxRounds,
    computedSummary: {
      winner: winner ? winner.material.name : null,
      score: winner ? Number(winner.score.toFixed(3)) : 0,
      pBest: winner ? Number(winner.pBest.toFixed(3)) : 0,
      massKg: winner ? Number(winner.massKg.toFixed(2)) : 0,
      costInr: winner ? Math.round(winner.cost.totalCostInr) : 0,
      deflectionMm: winner ? Number(winner.deflectionMm.toFixed(2)) : 0,
      thermalExpansionMm: winner ? Number(winner.thermalExpansionMm.toFixed(2)) : 0,
      factorOfSafety:
        winner && Number.isFinite(winner.factorOfSafety)
          ? Number(winner.factorOfSafety.toFixed(2))
          : null,
      beta:
        winner && Number.isFinite(winner.reliability.beta)
          ? Number(winner.reliability.beta.toFixed(2))
          : null,
      pfAnalytical: winner ? winner.reliability.pfAnalytical : 1,
      pfMc: winner ? winner.reliability.pfMc : 1,
      surv: winner ? Number(winner.surv.toFixed(3)) : 0,
      stopReason: det.stopReason,
    },
    candidatesDigest,
    proposerInitial: proposerRes1.data,
    criticInitial: criticRes1.data,
    proposerRevision,
    criticFinal,
    summaryReport: summaryRes.data,
    tokenUsage: {
      proposerCalls,
      criticCalls,
      reportCalls,
      totalTokens,
      cachedSteps,
    },
    keySources: {
      proposer: proposerRes1.keyEnvSource,
      critic: criticRes1.keyEnvSource,
      report: summaryRes.keyEnvSource,
    },
  };

  emit({ type: "result", result });
  return result;
}
