import { addVerificationRecord } from "./db.ts";
import {
  callGeminiStructured,
  type GeminiContentImage,
} from "./geminiClient.ts";

export interface DiagnosticsInput {
  machineType: string;
  symptoms: string;
  errorCodes: string;
  maintenanceHistory: string;
  equipmentManualNotes: string;
  sensorReadings: string;
  faultLogs: string;
  image?: GeminiContentImage;
  bypassCache?: boolean;
}

export interface DiagnosticsOutput {
  possibleFailureCauses: Array<{
    cause: string;
    likelihoodNote: string;
    supportingEvidence: string;
  }>;
  affectedSubsystem: string;
  potentialSeverity: "Low" | "Medium" | "High" | "Critical";
  missingInformation: string[];
  inspectionRequirements: string[];
  technicianVerificationRequirements: string[];
  imageObservations: string;
  unverifiedDisclaimer: string;
}

const DIAGNOSTICS_SCHEMA: Record<string, unknown> = {
  type: "object",
  properties: {
    possibleFailureCauses: {
      type: "array",
      items: {
        type: "object",
        properties: {
          cause: { type: "string" },
          likelihoodNote: { type: "string" },
          supportingEvidence: { type: "string" },
        },
        required: ["cause", "likelihoodNote", "supportingEvidence"],
      },
    },
    affectedSubsystem: { type: "string" },
    potentialSeverity: {
      type: "string",
      enum: ["Low", "Medium", "High", "Critical"],
    },
    missingInformation: { type: "array", items: { type: "string" } },
    inspectionRequirements: { type: "array", items: { type: "string" } },
    technicianVerificationRequirements: {
      type: "array",
      items: { type: "string" },
    },
    imageObservations: { type: "string" },
    unverifiedDisclaimer: { type: "string" },
  },
  required: [
    "possibleFailureCauses",
    "affectedSubsystem",
    "potentialSeverity",
    "missingInformation",
    "inspectionRequirements",
    "technicianVerificationRequirements",
    "imageObservations",
    "unverifiedDisclaimer",
  ],
};

export async function analyzeMachineFault(input: DiagnosticsInput) {
  const prompt = [
    `Machine Type: ${input.machineType}`,
    `Symptoms: ${input.symptoms}`,
    `Error Codes: ${input.errorCodes || "Not provided"}`,
    `Maintenance History: ${input.maintenanceHistory || "Not provided"}`,
    `Equipment Manual Notes: ${input.equipmentManualNotes || "Not provided"}`,
    `Sensor Readings: ${input.sensorReadings || "Not provided"}`,
    `Fault Logs: ${input.faultLogs || "Not provided"}`,
    input.image
      ? "An equipment photograph is attached. Describe only observable cues and avoid guessing unseen defects."
      : "No image attached.",
  ].join("\n");

  const res = await callGeminiStructured<DiagnosticsOutput>({
    role: "diagnostics",
    thinkingLevel: "low",
    bypassCache: input.bypassCache,
    images: input.image ? [input.image] : undefined,
    systemInstruction:
      "You are an industrial machine fault diagnostic assistant. Analyze supplied symptoms, logs, readings, and optional equipment photos. NEVER claim a diagnosis is confirmed; frame every item as a candidate hypothesis requiring qualified technician verification and lockout/tagout (LOTO) compliance. Clearly list missing data.",
    prompt,
    schema: DIAGNOSTICS_SCHEMA,
    cachePayload: {
      machineType: input.machineType,
      symptoms: input.symptoms,
      errorCodes: input.errorCodes,
      maintenanceHistory: input.maintenanceHistory,
      equipmentManualNotes: input.equipmentManualNotes,
      sensorReadings: input.sensorReadings,
      faultLogs: input.faultLogs,
      imgPrefix: input.image ? input.image.base64Data.slice(0, 64) : null,
      imgLen: input.image ? input.image.base64Data.length : 0,
    },
  });

  const ver = addVerificationRecord({
    module: "diagnostics",
    title: `Fault analysis — ${input.machineType} (${res.data.potentialSeverity})`,
    summary: `Subsystem: ${res.data.affectedSubsystem}. Top hypothesis: ${res.data.possibleFailureCauses[0]?.cause ?? "Review required"}.`,
    payloadPreview: `errorCodes=${input.errorCodes || "none"} · image=${input.image ? "attached" : "none"}`,
  });

  return {
    verificationId: ver.id,
    model: res.model,
    cached: res.cached,
    latencyMs: res.latencyMs,
    keyEnvSource: res.keyEnvSource,
    usage: res.usage,
    diagnosis: res.data,
  };
}
