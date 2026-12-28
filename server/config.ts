import dotenv from "dotenv";

dotenv.config();

export type AgentRole = "proposer" | "critic" | "diagnostics" | "safety_report";

export const GEMINI_MODEL = (
  process.env.GEMINI_MODEL || "gemini-helium"
).trim();

export const MAX_OUTPUT_TOKENS = Math.max(
  256,
  Math.min(8192, Number(process.env.GEMINI_MAX_OUTPUT_TOKENS) || 1800),
);

export const DEFAULT_DAILY_TOKEN_BUDGET = Math.max(
  10_000,
  Number(process.env.GEMINI_DAILY_TOKEN_BUDGET) || 250_000,
);

export const DEFAULT_DAILY_REQUEST_BUDGET = Math.max(
  10,
  Number(process.env.GEMINI_DAILY_REQUEST_BUDGET) || 150,
);

export const DEFAULT_MAX_DEBATE_ROUNDS = Math.max(
  1,
  Math.min(3, Number(process.env.GEMINI_MAX_DEBATE_ROUNDS) || 2),
);

export const MAX_UPLOAD_BYTES = 6 * 1024 * 1024; // 6 MB image cap
export const ALLOWED_IMAGE_MIME_TYPES = new Set([
  "image/png",
  "image/jpeg",
  "image/webp",
]);

export const PORT = Number(process.env.PORT) || 3000;

/**
 * Resolves the API key for an agent role strictly from server-side env vars.
 * Never logs, serializes, or returns key material.
 */
export function resolveRoleApiKey(role: AgentRole): {
  key: string | undefined;
  source: string;
} {
  const envMap: Record<AgentRole, string> = {
    proposer: "GEMINI_API_KEY_1",
    critic: "GEMINI_API_KEY_2",
    diagnostics: "GEMINI_API_KEY_3",
    safety_report: "GEMINI_API_KEY_4",
  };
  const specificName = envMap[role];
  const specificVal = process.env[specificName]?.trim();
  if (specificVal) {
    return { key: specificVal, source: specificName };
  }
  const fallbackVal = process.env.GEMINI_API_KEY?.trim();
  if (fallbackVal) {
    return { key: fallbackVal, source: "GEMINI_API_KEY" };
  }
  return { key: undefined, source: "unconfigured" };
}

export function getRoleKeyPresence(): Record<
  AgentRole,
  { configured: boolean; keyEnvSource: string }
> {
  const roles: AgentRole[] = [
    "proposer",
    "critic",
    "diagnostics",
    "safety_report",
  ];
  const out = {} as Record<
    AgentRole,
    { configured: boolean; keyEnvSource: string }
  >;
  for (const r of roles) {
    const resolved = resolveRoleApiKey(r);
    out[r] = {
      configured: Boolean(resolved.key),
      keyEnvSource: resolved.source,
    };
  }
  return out;
}
