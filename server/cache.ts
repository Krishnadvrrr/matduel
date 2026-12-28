import crypto from "node:crypto";
import type { AgentRole } from "./config.ts";
import { getStore, saveStore } from "./db.ts";

const REFERENCE_DATA_VERSION = "matduel-ref-v1";
const MAX_CACHE_ENTRIES = 120;

function canonicalize(value: unknown): string {
  if (value === null || typeof value !== "object") {
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) {
    return `[${value.map(canonicalize).join(",")}]`;
  }
  const obj = value as Record<string, unknown>;
  const keys = Object.keys(obj).sort();
  return `{${keys.map((k) => `${JSON.stringify(k)}:${canonicalize(obj[k])}`).join(",")}}`;
}

export function computeCacheKey(
  role: AgentRole,
  model: string,
  payload: unknown,
): string {
  const raw = `${REFERENCE_DATA_VERSION}|${role}|${model}|${canonicalize(payload)}`;
  return crypto.createHash("sha256").update(raw).digest("hex");
}

export function getCachedResponse<T>(key: string): T | null {
  const store = getStore();
  const entry = store.cache[key];
  if (!entry) return null;
  entry.hitCount += 1;
  store.modules[entry.module].cacheHits += 1;
  saveStore(store);
  return entry.data as T;
}

export function setCachedResponse(
  key: string,
  role: AgentRole,
  model: string,
  data: unknown,
): void {
  const store = getStore();
  store.cache[key] = {
    hash: key,
    module: role,
    model,
    createdAt: new Date().toISOString(),
    hitCount: 0,
    data,
  };
  const keys = Object.keys(store.cache);
  if (keys.length > MAX_CACHE_ENTRIES) {
    keys.sort(
      (a, b) =>
        new Date(store.cache[a].createdAt).getTime() -
        new Date(store.cache[b].createdAt).getTime(),
    );
    const excess = keys.length - MAX_CACHE_ENTRIES;
    for (let i = 0; i < excess; i++) {
      delete store.cache[keys[i]];
    }
  }
  saveStore(store);
}

export function clearCache(): number {
  const store = getStore();
  const count = Object.keys(store.cache).length;
  store.cache = {};
  saveStore(store);
  return count;
}
