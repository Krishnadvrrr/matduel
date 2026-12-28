import express from "express";
import path from "node:path";
import fs from "node:fs";
import { createServer as createViteServer } from "vite";
import {
  ALLOWED_IMAGE_MIME_TYPES,
  GEMINI_MODEL,
  MAX_OUTPUT_TOKENS,
  MAX_UPLOAD_BYTES,
  PORT,
  getRoleKeyPresence,
} from "./server/config.ts";
import { clearCache } from "./server/cache.ts";
import { getStore, updateVerificationDecision } from "./server/db.ts";
import {
  GeminiApiError,
  type GeminiContentImage,
} from "./server/geminiClient.ts";
import { runLiveMaterialDebate } from "./server/agents.ts";
import { analyzeMachineFault } from "./server/diagnostics.ts";
import { analyzeWorkplaceSafety } from "./server/safety.ts";
import { getUsageSnapshot, updateBudgetSettings } from "./server/usage.ts";
import type { PartSpec } from "./src/core/config.ts";

function parseSpec(raw: unknown): PartSpec {
  const o = (raw ?? {}) as Record<string, unknown>;
  const num = (k: string, min: number, max: number, def: number) => {
    const v = Number(o[k]);
    if (!Number.isFinite(v)) return def;
    return Math.min(max, Math.max(min, v));
  };
  return {
    partType: String(o.partType || "battery tray").slice(0, 60),
    bM: num("bM", 0.05, 5, 1.2),
    lM: num("lM", 0.05, 5, 1.6),
    stiffnessNM: num("stiffnessNM", 100, 500_000, 10_000),
    loadFN: num("loadFN", 0, 50_000, 900),
    maxMassKg: num("maxMassKg", 0.5, 500, 55),
    maxCostInr: num("maxCostInr", 500, 500_000, 45_000),
    annualVolume: Math.round(num("annualVolume", 100, 1_000_000, 50_000)),
    joinedTo: String(o.joinedTo || "mild steel").slice(0, 60),
    wWeight: num("wWeight", 0, 1, 0.45),
    wCost: num("wCost", 0, 1, 0.35),
    wRepair: num("wRepair", 0, 1, 0.2),
  };
}

function parseOptionalImage(raw: unknown): GeminiContentImage | undefined {
  if (!raw || typeof raw !== "object") return undefined;
  const o = raw as Record<string, unknown>;
  const mimeType = String(o.mimeType || "").trim().toLowerCase();
  const base64Data = String(o.base64Data || "").trim();
  if (!mimeType || !base64Data) return undefined;
  if (!ALLOWED_IMAGE_MIME_TYPES.has(mimeType)) {
    throw new GeminiApiError(
      `Unsupported image type '${mimeType}'. Allowed: PNG, JPEG, WebP.`,
      400,
      "INVALID_IMAGE_TYPE",
    );
  }
  const approxBytes = Math.ceil((base64Data.length * 3) / 4);
  if (approxBytes > MAX_UPLOAD_BYTES) {
    throw new GeminiApiError(
      "Uploaded image exceeds 6 MB limit.",
      413,
      "IMAGE_TOO_LARGE",
    );
  }
  return { mimeType, base64Data };
}

async function startServer() {
  const app = express();
  app.use(express.json({ limit: "10mb" }));

  // 1. Gemini status & role-key presence (NEVER returns key values)
  app.get("/api/gemini/status", (_req, res) => {
    const roles = getRoleKeyPresence();
    const anyConfigured = Object.values(roles).some((r) => r.configured);
    const usage = getUsageSnapshot();
    res.json({
      connected: anyConfigured,
      model: GEMINI_MODEL,
      maxOutputTokens: MAX_OUTPUT_TOKENS,
      roles,
      dayKey: usage.dayKey,
      lastSuccessfulRequestAt: usage.lastSuccessfulRequestAt,
      lastError: usage.lastError,
      budget: usage.budget,
      totals: usage.totals,
    });
  });

  // 2. Centralized usage stats
  app.get("/api/usage", (_req, res) => {
    res.json(getUsageSnapshot());
  });

  // 3. Update budget & debate round controls
  app.post("/api/usage/budget", (req, res) => {
    const updated = updateBudgetSettings(req.body ?? {});
    res.json({ budget: updated, snapshot: getUsageSnapshot() });
  });

  // 4. Clear response cache
  app.post("/api/cache/clear", (_req, res) => {
    const removed = clearCache();
    res.json({ clearedEntries: removed });
  });

  // 5. Human verification queue
  app.get("/api/verifications", (_req, res) => {
    const store = getStore();
    res.json({ items: store.verifications });
  });

  app.post("/api/verifications/:id/decide", (req, res) => {
    const { decision, reviewerName, reviewerNote } = req.body ?? {};
    if (!["approved", "revision_requested", "rejected"].includes(decision)) {
      res.status(400).json({ error: "Invalid verification decision." });
      return;
    }
    const updated = updateVerificationDecision(
      req.params.id,
      decision,
      String(reviewerName || "Engineer"),
      String(reviewerNote || ""),
    );
    if (!updated) {
      res.status(404).json({ error: "Verification record not found." });
      return;
    }
    res.json({ item: updated });
  });

  // 6. Live Gemini Material Selection Debate (NDJSON streaming stages)
  app.post("/api/materials/debate/stream", async (req, res) => {
    res.setHeader("Content-Type", "application/x-ndjson; charset=utf-8");
    res.setHeader("Cache-Control", "no-cache");
    res.setHeader("Connection", "keep-alive");

    const writeEvent = (payload: unknown) => {
      res.write(`${JSON.stringify(payload)}\n`);
    };

    try {
      const spec = parseSpec(req.body?.spec);
      const nMcRuns = Math.max(
        500,
        Math.min(50_000, Math.round(Number(req.body?.nMcRuns) || 10_000)),
      );
      const seed = Math.max(
        0,
        Math.min(999_999, Math.round(Number(req.body?.seed) || 42)),
      );
      const maxRounds = req.body?.maxRounds
        ? Number(req.body.maxRounds)
        : undefined;
      const bypassCache = Boolean(req.body?.bypassCache);

      await runLiveMaterialDebate(
        spec,
        { nMcRuns, seed, maxRounds, bypassCache },
        (ev) => writeEvent(ev),
      );
    } catch (err) {
      const gErr =
        err instanceof GeminiApiError
          ? err
          : new GeminiApiError(
              err instanceof Error ? err.message : "Debate execution failed.",
              502,
            );
      writeEvent({
        type: "error",
        error: gErr.message,
        code: gErr.code,
      });
    } finally {
      res.end();
    }
  });

  // 7. Live Gemini Machine Fault Analysis (multimodal optional)
  app.post("/api/diagnostics/analyze", async (req, res) => {
    try {
      const machineType = String(req.body?.machineType || "").trim();
      const symptoms = String(req.body?.symptoms || "").trim();
      if (!machineType || !symptoms) {
        res.status(400).json({
          error: "Both machine type and symptoms are required.",
          code: "VALIDATION_ERROR",
        });
        return;
      }
      const image = parseOptionalImage(req.body?.image);
      const out = await analyzeMachineFault({
        machineType: machineType.slice(0, 120),
        symptoms: symptoms.slice(0, 3000),
        errorCodes: String(req.body?.errorCodes || "").slice(0, 500),
        maintenanceHistory: String(req.body?.maintenanceHistory || "").slice(0, 2000),
        equipmentManualNotes: String(req.body?.equipmentManualNotes || "").slice(0, 2000),
        sensorReadings: String(req.body?.sensorReadings || "").slice(0, 1500),
        faultLogs: String(req.body?.faultLogs || "").slice(0, 2500),
        image,
        bypassCache: Boolean(req.body?.bypassCache),
      });
      res.json(out);
    } catch (err) {
      const status = err instanceof GeminiApiError ? err.status : 502;
      const code = err instanceof GeminiApiError ? err.code : "DIAGNOSTICS_ERROR";
      res.status(status).json({
        error: err instanceof Error ? err.message : "Machine fault analysis failed.",
        code,
      });
    }
  });

  // 8. Live Gemini Workplace Safety Analysis (multimodal optional)
  app.post("/api/safety/analyze", async (req, res) => {
    try {
      const workplaceDescription = String(
        req.body?.workplaceDescription || "",
      ).trim();
      if (!workplaceDescription) {
        res.status(400).json({
          error: "Workplace description is required.",
          code: "VALIDATION_ERROR",
        });
        return;
      }
      const image = parseOptionalImage(req.body?.image);
      const out = await analyzeWorkplaceSafety({
        workplaceDescription: workplaceDescription.slice(0, 3000),
        machineryList: String(req.body?.machineryList || "").slice(0, 1500),
        workerActivities: String(req.body?.workerActivities || "").slice(0, 1500),
        factoryLayout: String(req.body?.factoryLayout || "").slice(0, 1500),
        existingSafetyMeasures: String(req.body?.existingSafetyMeasures || "").slice(0, 1500),
        environmentalConditions: String(req.body?.environmentalConditions || "").slice(0, 1000),
        image,
        bypassCache: Boolean(req.body?.bypassCache),
      });
      res.json(out);
    } catch (err) {
      const status = err instanceof GeminiApiError ? err.status : 502;
      const code = err instanceof GeminiApiError ? err.code : "SAFETY_ERROR";
      res.status(status).json({
        error: err instanceof Error ? err.message : "Safety analysis failed.",
        code,
      });
    }
  });

  // Serve Vite dev middleware in dev or static dist/ in production
  const distPath = path.resolve(process.cwd(), "dist");
  const isProd = process.env.NODE_ENV === "production" && fs.existsSync(distPath);

  if (isProd) {
    app.use(express.static(distPath));
    app.get("*", (_req, res) => {
      res.sendFile(path.join(distPath, "index.html"));
    });
  } else {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: "spa",
    });
    app.use(vite.middlewares);
  }

  app.listen(PORT, "0.0.0.0", () => {
    console.log(`MatDuel server listening on http://localhost:${PORT} (model: ${GEMINI_MODEL})`);
  });
}

startServer().catch((err) => {
  console.error("Failed to start MatDuel server:", err);
  process.exit(1);
});
