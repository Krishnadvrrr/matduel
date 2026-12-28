import type { AgentRole } from "./config.ts";
import { getStore, saveStore } from "./db.ts";

export interface UsageTokenCounts {
  inputTokens: number;
  outputTokens: number;
  thoughtTokens: number;
  totalTokens: number;
}

export function checkBudgetAvailable(role: AgentRole): {
  allowed: boolean;
  reason?: string;
} {
  const store = getStore();
  const allModules = Object.values(store.modules);
  const usedRequests = allModules.reduce((acc, m) => acc + m.requests, 0);
  const usedTokens = allModules.reduce((acc, m) => acc + m.totalTokens, 0);

  if (usedRequests >= store.budget.dailyRequestBudget) {
    return {
      allowed: false,
      reason: `Daily application request budget exhausted (${usedRequests}/${store.budget.dailyRequestBudget}). Increase budget in Gemini Hub.`,
    };
  }
  if (usedTokens >= store.budget.dailyTokenBudget) {
    return {
      allowed: false,
      reason: `Daily application token budget exhausted (${usedTokens.toLocaleString()}/${store.budget.dailyTokenBudget.toLocaleString()}). Increase budget in Gemini Hub.`,
    };
  }
  if (store.budget.equalAllocation) {
    const perModuleTokenCap = Math.ceil(store.budget.dailyTokenBudget / 4);
    if (store.modules[role].totalTokens >= perModuleTokenCap) {
      return {
        allowed: false,
        reason: `Equal-allocation quota reached for module '${role}' (${store.modules[role].totalTokens.toLocaleString()}/${perModuleTokenCap.toLocaleString()} tokens).`,
      };
    }
  }
  return { allowed: true };
}

export function recordSuccess(role: AgentRole, tokens: UsageTokenCounts): void {
  const store = getStore();
  const mod = store.modules[role];
  mod.requests += 1;
  mod.inputTokens += tokens.inputTokens;
  mod.outputTokens += tokens.outputTokens;
  mod.thoughtTokens += tokens.thoughtTokens;
  mod.totalTokens += tokens.totalTokens;
  const now = new Date().toISOString();
  mod.lastSuccessAt = now;
  store.lastSuccessfulRequestAt = now;
  saveStore(store);
}

export function recordError(role: AgentRole, message: string): void {
  const store = getStore();
  const mod = store.modules[role];
  mod.errors += 1;
  mod.lastError = message.slice(0, 400);
  store.lastError = {
    at: new Date().toISOString(),
    module: role,
    message: message.slice(0, 400),
  };
  saveStore(store);
}

export function updateBudgetSettings(patch: {
  dailyTokenBudget?: number;
  dailyRequestBudget?: number;
  equalAllocation?: boolean;
  maxDebateRounds?: number;
}) {
  const store = getStore();
  if (typeof patch.dailyTokenBudget === "number" && Number.isFinite(patch.dailyTokenBudget)) {
    store.budget.dailyTokenBudget = Math.max(5000, Math.min(5_000_000, Math.round(patch.dailyTokenBudget)));
  }
  if (typeof patch.dailyRequestBudget === "number" && Number.isFinite(patch.dailyRequestBudget)) {
    store.budget.dailyRequestBudget = Math.max(5, Math.min(10_000, Math.round(patch.dailyRequestBudget)));
  }
  if (typeof patch.equalAllocation === "boolean") {
    store.budget.equalAllocation = patch.equalAllocation;
  }
  if (typeof patch.maxDebateRounds === "number" && Number.isFinite(patch.maxDebateRounds)) {
    store.budget.maxDebateRounds = Math.max(1, Math.min(3, Math.round(patch.maxDebateRounds)));
  }
  saveStore(store);
  return store.budget;
}

export function getUsageSnapshot() {
  const store = getStore();
  const entries = Object.values(store.modules);
  const totalRequests = entries.reduce((acc, m) => acc + m.requests, 0);
  const totalCacheHits = entries.reduce((acc, m) => acc + m.cacheHits, 0);
  const totalErrors = entries.reduce((acc, m) => acc + m.errors, 0);
  const totalInputTokens = entries.reduce((acc, m) => acc + m.inputTokens, 0);
  const totalOutputTokens = entries.reduce((acc, m) => acc + m.outputTokens, 0);
  const totalThoughtTokens = entries.reduce((acc, m) => acc + m.thoughtTokens, 0);
  const totalTokens = entries.reduce((acc, m) => acc + m.totalTokens, 0);

  return {
    dayKey: store.dayKey,
    budget: store.budget,
    totals: {
      requests: totalRequests,
      cacheHits: totalCacheHits,
      errors: totalErrors,
      inputTokens: totalInputTokens,
      outputTokens: totalOutputTokens,
      thoughtTokens: totalThoughtTokens,
      totalTokens,
      remainingRequests: Math.max(0, store.budget.dailyRequestBudget - totalRequests),
      remainingTokens: Math.max(0, store.budget.dailyTokenBudget - totalTokens),
      cachedEntries: Object.keys(store.cache).length,
    },
    modules: store.modules,
    lastSuccessfulRequestAt: store.lastSuccessfulRequestAt,
    lastError: store.lastError,
  };
}
