import { GoogleGenAI } from "@google/genai";
import {
  GEMINI_MODEL,
  MAX_OUTPUT_TOKENS,
  resolveRoleApiKey,
  type AgentRole,
} from "./config.ts";
import {
  computeCacheKey,
  getCachedResponse,
  setCachedResponse,
} from "./cache.ts";
import {
  checkBudgetAvailable,
  recordError,
  recordSuccess,
  type UsageTokenCounts,
} from "./usage.ts";

// Client pool indexed by resolved key hash? No — keep one client per role/source
const clientCache = new Map<string, GoogleGenAI>();
// In-flight deduplication map keyed by cache hash
const inFlightRequests = new Map<string, Promise<GeminiJsonResult<unknown>>>();
// Simple FIFO request queue (concurrency 1 per process to honor quotas smoothly)
let queueTail: Promise<void> = Promise.resolve();

function getClient(role: AgentRole): { ai: GoogleGenAI; source: string } {
  const { key, source } = resolveRoleApiKey(role);
  if (!key) {
    throw new GeminiApiError(
      `No Gemini API key configured for role '${role}'. Set GEMINI_API_KEY in Settings > Secrets.`,
      503,
      "MISSING_API_KEY",
    );
  }
  const existing = clientCache.get(source);
  if (existing) {
    return { ai: existing, source };
  }
  const created = new GoogleGenAI({
    apiKey: key,
    httpOptions: { headers: { "User-Agent": "aistudio-build" } },
  });
  clientCache.set(source, created);
  return { ai: created, source };
}

export class GeminiApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status = 502, code = "GEMINI_ERROR") {
    super(message);
    this.name = "GeminiApiError";
    this.status = status;
    this.code = code;
  }
}

export interface GeminiContentImage {
  mimeType: string;
  base64Data: string;
}

export interface GeminiJsonRequest {
  role: AgentRole;
  systemInstruction: string;
  prompt: string;
  images?: GeminiContentImage[];
  schema: Record<string, unknown>;
  cachePayload: unknown;
  bypassCache?: boolean;
  thinkingLevel?: "minimal" | "low" | "medium";
}

export interface GeminiJsonResult<T> {
  data: T;
  model: string;
  cached: boolean;
  latencyMs: number;
  keyEnvSource: string;
  usage: UsageTokenCounts;
}

function enqueue<T>(fn: () => Promise<T>): Promise<T> {
  const run = queueTail.then(fn, fn);
  queueTail = run.then(
    () => undefined,
    () => undefined,
  );
  return run;
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function isRetryableError(err: unknown): boolean {
  if (!err || typeof err !== "object") return false;
  const status = Number((err as { status?: number }).status || 0);
  const msg = String((err as { message?: string }).message || "").toLowerCase();
  if (status === 429 || status === 500 || status === 503 || status === 504) {
    return true;
  }
  return (
    msg.includes("resource_exhausted") ||
    msg.includes("temporarily unavailable") ||
    msg.includes("deadline") ||
    msg.includes("fetch failed")
  );
}

function normalizeError(err: unknown, role: AgentRole): GeminiApiError {
  if (err instanceof GeminiApiError) return err;
  const status = Number((err as { status?: number })?.status || 502);
  const rawMsg =
    err instanceof Error ? err.message : "Unknown Gemini API failure";
  // Ensure no key material can ever leak into error strings
  const sanitized = rawMsg.replace(/[A-Za-z0-9._-]{32,}/g, "[redacted]");
  if (status === 429 || sanitized.toLowerCase().includes("resource_exhausted")) {
    return new GeminiApiError(
      `Gemini quota or rate limit reached on module '${role}'. Wait briefly or check your API tier in Settings > Secrets.`,
      429,
      "RATE_LIMITED",
    );
  }
  if (
    status === 401 ||
    status === 403 ||
    sanitized.toLowerCase().includes("api_key_invalid")
  ) {
    return new GeminiApiError(
      `Gemini authentication failed for module '${role}'. Verify GEMINI_API_KEY in Settings > Secrets.`,
      403,
      "AUTH_FAILED",
    );
  }
  return new GeminiApiError(
    `Gemini request failed on module '${role}': ${sanitized}`,
    status >= 400 && status < 600 ? status : 502,
    "UPSTREAM_ERROR",
  );
}

function extractUsage(rawUsage: unknown): UsageTokenCounts {
  const u = (rawUsage ?? {}) as Record<string, unknown>;
  const inputTokens = Number(u.total_input_tokens ?? u.initial_input_tokens ?? 0);
  const outputTokens = Number(u.total_output_tokens ?? 0);
  const thoughtTokens = Number(u.total_thought_tokens ?? 0);
  const totalTokens = Number(
    u.total_tokens ?? inputTokens + outputTokens + thoughtTokens,
  );
  return { inputTokens, outputTokens, thoughtTokens, totalTokens };
}

export async function callGeminiStructured<T>(
  req: GeminiJsonRequest,
): Promise<GeminiJsonResult<T>> {
  const model = GEMINI_MODEL;
  const cacheKey = computeCacheKey(req.role, model, {
    payload: req.cachePayload,
    hasImages: Boolean(req.images?.length),
  });

  if (!req.bypassCache) {
    const hit = getCachedResponse<T>(cacheKey);
    if (hit !== null) {
      const { source } = resolveRoleApiKey(req.role);
      return {
        data: hit,
        model,
        cached: true,
        latencyMs: 0,
        keyEnvSource: source,
        usage: { inputTokens: 0, outputTokens: 0, thoughtTokens: 0, totalTokens: 0 },
      };
    }
  }

  // Duplicate in-flight request deduplication
  const inflight = inFlightRequests.get(cacheKey);
  if (inflight) {
    return (await inflight) as GeminiJsonResult<T>;
  }

  const budgetCheck = checkBudgetAvailable(req.role);
  if (!budgetCheck.allowed) {
    recordError(req.role, budgetCheck.reason || "Budget exceeded");
    throw new GeminiApiError(
      budgetCheck.reason || "Daily Gemini budget exceeded.",
      429,
      "BUDGET_EXCEEDED",
    );
  }

  const promise = enqueue(async () => {
    const start = Date.now();
    const { ai, source } = getClient(req.role);

    const input:
      | string
      | Array<
          | { type: "text"; text: string }
          | { type: "image"; mime_type: string; data: string }
        > =
      req.images && req.images.length > 0
        ? [
            ...req.images.map((img) => ({
              type: "image" as const,
              mime_type: img.mimeType,
              data: img.base64Data,
            })),
            { type: "text" as const, text: req.prompt },
          ]
        : req.prompt;

    let lastErr: unknown;
    const maxAttempts = 3;

    for (let attempt = 1; attempt <= maxAttempts; attempt++) {
      try {
        const res = await ai.interactions.create({
          model,
          input,
          system_instruction: req.systemInstruction,
          generation_config: {
            thinking_level: req.thinkingLevel ?? "low",
            max_output_tokens: MAX_OUTPUT_TOKENS,
          },
          response_format: {
            type: "text",
            mime_type: "application/json",
            schema: req.schema,
          },
          store: false,
        });

        const text = res.output_text?.trim();
        if (!text) {
          throw new GeminiApiError(
            `Gemini returned an empty response for module '${req.role}'.`,
            502,
            "EMPTY_RESPONSE",
          );
        }

        let parsed: T;
        try {
          parsed = JSON.parse(text) as T;
        } catch {
          throw new GeminiApiError(
            `Gemini returned non-JSON output for module '${req.role}'.`,
            502,
            "INVALID_JSON",
          );
        }

        const usage = extractUsage(res.usage);
        recordSuccess(req.role, usage);
        if (!req.bypassCache) {
          setCachedResponse(cacheKey, req.role, res.model || model, parsed);
        }

        return {
          data: parsed,
          model: res.model || model,
          cached: false,
          latencyMs: Date.now() - start,
          keyEnvSource: source,
          usage,
        } satisfies GeminiJsonResult<T>;
      } catch (err) {
        lastErr = err;
        if (attempt < maxAttempts && isRetryableError(err)) {
          await sleep(600 * Math.pow(2, attempt - 1));
          continue;
        }
        break;
      }
    }

    const normalized = normalizeError(lastErr, req.role);
    recordError(req.role, normalized.message);
    throw normalized;
  });

  inFlightRequests.set(cacheKey, promise as Promise<GeminiJsonResult<unknown>>);
  try {
    return await promise;
  } finally {
    inFlightRequests.delete(cacheKey);
  }
}
