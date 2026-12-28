import { addVerificationRecord } from "./db.ts";
import {
  callGeminiStructured,
  type GeminiContentImage,
} from "./geminiClient.ts";

export interface SafetyInput {
  workplaceDescription: string;
  machineryList: string;
  workerActivities: string;
  factoryLayout: string;
  existingSafetyMeasures: string;
  environmentalConditions: string;
  image?: GeminiContentImage;
  bypassCache?: boolean;
}

export interface SafetyOutput {
  identifiedHazards: Array<{
    hazard: string;
    category: string;
    riskSuggestion: "Low" | "Moderate" | "High" | "Critical";
    rationale: string;
  }>;
  exposureConcerns: string[];
  recommendedControlsForReview: string[];
  missingSafetyInformation: string[];
  inspectionRequirements: string[];
  humanVerificationChecklist: string[];
  imageObservations: string;
  certificationDisclaimer: string;
}

const SAFETY_SCHEMA: Record<string, unknown> = {
  type: "object",
  properties: {
    identifiedHazards: {
      type: "array",
      items: {
        type: "object",
        properties: {
          hazard: { type: "string" },
          category: { type: "string" },
          riskSuggestion: {
            type: "string",
            enum: ["Low", "Moderate", "High", "Critical"],
          },
          rationale: { type: "string" },
        },
        required: ["hazard", "category", "riskSuggestion", "rationale"],
      },
    },
    exposureConcerns: { type: "array", items: { type: "string" } },
    recommendedControlsForReview: { type: "array", items: { type: "string" } },
    missingSafetyInformation: { type: "array", items: { type: "string" } },
    inspectionRequirements: { type: "array", items: { type: "string" } },
    humanVerificationChecklist: { type: "array", items: { type: "string" } },
    imageObservations: { type: "string" },
    certificationDisclaimer: { type: "string" },
  },
  required: [
    "identifiedHazards",
    "exposureConcerns",
    "recommendedControlsForReview",
    "missingSafetyInformation",
    "inspectionRequirements",
    "humanVerificationChecklist",
    "imageObservations",
    "certificationDisclaimer",
  ],
};

export async function analyzeWorkplaceSafety(input: SafetyInput) {
  const prompt = [
    `Workplace Description: ${input.workplaceDescription}`,
    `Machinery List: ${input.machineryList || "Not provided"}`,
    `Worker Activities: ${input.workerActivities || "Not provided"}`,
    `Factory Layout: ${input.factoryLayout || "Not provided"}`,
    `Existing Safety Measures: ${input.existingSafetyMeasures || "Not provided"}`,
    `Environmental Conditions: ${input.environmentalConditions || "Not provided"}`,
    input.image
      ? "A workplace photograph is attached. Note only observable visual hazards and explicitly state anything obscured or unverified."
      : "No image attached.",
  ].join("\n");

  const res = await callGeminiStructured<SafetyOutput>({
    role: "safety_report",
    thinkingLevel: "low",
    bypassCache: input.bypassCache,
    images: input.image ? [input.image] : undefined,
    systemInstruction:
      "You are an occupational safety pre-screening assistant. Identify potential hazards, exposure concerns, missing data, and recommended hierarchy-of-controls measures for professional EHS review. NEVER certify a workplace as safe or compliant. Every output requires on-site inspection and human EHS sign-off.",
    prompt,
    schema: SAFETY_SCHEMA,
    cachePayload: {
      workplaceDescription: input.workplaceDescription,
      machineryList: input.machineryList,
      workerActivities: input.workerActivities,
      factoryLayout: input.factoryLayout,
      existingSafetyMeasures: input.existingSafetyMeasures,
      environmentalConditions: input.environmentalConditions,
      imgPrefix: input.image ? input.image.base64Data.slice(0, 64) : null,
      imgLen: input.image ? input.image.base64Data.length : 0,
    },
  });

  const ver = addVerificationRecord({
    module: "safety",
    title: `Safety review — ${input.workplaceDescription.slice(0, 48)}`,
    summary: `${res.data.identifiedHazards.length} potential hazards flagged for professional EHS review.`,
    payloadPreview: `image=${input.image ? "attached" : "none"} · checklist=${res.data.humanVerificationChecklist.length} items`,
  });

  return {
    verificationId: ver.id,
    model: res.model,
    cached: res.cached,
    latencyMs: res.latencyMs,
    keyEnvSource: res.keyEnvSource,
    usage: res.usage,
    assessment: res.data,
  };
}
