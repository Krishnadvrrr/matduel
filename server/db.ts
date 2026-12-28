import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import {
  DEFAULT_DAILY_REQUEST_BUDGET,
  DEFAULT_DAILY_TOKEN_BUDGET,
  type AgentRole,
} from "./config.ts";

export interface ModuleUsageStats {
  requests: number;
  cacheHits: number;
  errors: number;
  inputTokens: number;
  outputTokens: number;
  thoughtTokens: number;
  totalTokens: number;
  lastSuccessAt: string | null;
  lastError: string | null;
}

export interface VerificationRecord {
  id: string;
  createdAt: string;
  module: "materials" | "diagnostics" | "safety";
  title: string;
  summary: string;
  status: "pending_review" | "approved" | "revision_requested" | "rejected";
  reviewerName: string | null;
  reviewerNote: string | null;
  reviewedAt: string | null;
  payloadPreview: string;
}

export interface CacheEntry {
  hash: string;
  module: AgentRole;
  model: string;
  createdAt: string;
  hitCount: number;
  data: unknown;
}

export interface StoreSchema {
  dayKey: string;
  budget: {
    dailyTokenBudget: number;
    dailyRequestBudget: number;
    equalAllocation: boolean;
    maxDebateRounds: number;
  };
  modules: Record<AgentRole, ModuleUsageStats>;
  lastSuccessfulRequestAt: string | null;
  lastError: { at: string; module: AgentRole; message: string } | null;
  cache: Record<string, CacheEntry>;
  verifications: VerificationRecord[];
}

const DATA_DIR = path.resolve(process.cwd(), ".data");
const STORE_PATH = path.join(DATA_DIR, "matduel_store.json");

function todayKey(): string {
  return new Date().toISOString().slice(0, 10);
}

function emptyModule(): ModuleUsageStats {
  return {
    requests: 0,
    cacheHits: 0,
    errors: 0,
    inputTokens: 0,
    outputTokens: 0,
    thoughtTokens: 0,
    totalTokens: 0,
    lastSuccessAt: null,
    lastError: null,
  };
}

function createInitialStore(): StoreSchema {
  return {
    dayKey: todayKey(),
    budget: {
      dailyTokenBudget: DEFAULT_DAILY_TOKEN_BUDGET,
      dailyRequestBudget: DEFAULT_DAILY_REQUEST_BUDGET,
      equalAllocation: true,
      maxDebateRounds: 2,
    },
    modules: {
      proposer: emptyModule(),
      critic: emptyModule(),
      diagnostics: emptyModule(),
      safety_report: emptyModule(),
    },
    lastSuccessfulRequestAt: null,
    lastError: null,
    cache: {},
    verifications: [],
  };
}

let cachedStore: StoreSchema | null = null;

function ensureDir() {
  if (!fs.existsSync(DATA_DIR)) {
    fs.mkdirSync(DATA_DIR, { recursive: true });
  }
}

export function getStore(): StoreSchema {
  if (!cachedStore) {
    ensureDir();
    if (fs.existsSync(STORE_PATH)) {
      try {
        const raw = fs.readFileSync(STORE_PATH, "utf-8");
        cachedStore = JSON.parse(raw) as StoreSchema;
      } catch {
        cachedStore = createInitialStore();
      }
    } else {
      cachedStore = createInitialStore();
    }
  }
  // Reset daily counters automatically on day rollover while retaining history/verifications
  const today = todayKey();
  if (cachedStore.dayKey !== today) {
    cachedStore.dayKey = today;
    cachedStore.modules = {
      proposer: emptyModule(),
      critic: emptyModule(),
      diagnostics: emptyModule(),
      safety_report: emptyModule(),
    };
    saveStore(cachedStore);
  }
  return cachedStore;
}

export function saveStore(store: StoreSchema): void {
  ensureDir();
  const tmpPath = `${STORE_PATH}.${crypto.randomBytes(4).toString("hex")}.tmp`;
  fs.writeFileSync(tmpPath, JSON.stringify(store, null, 2), "utf-8");
  fs.renameSync(tmpPath, STORE_PATH);
  cachedStore = store;
}

export function addVerificationRecord(
  input: Omit<
    VerificationRecord,
    "id" | "createdAt" | "status" | "reviewerName" | "reviewerNote" | "reviewedAt"
  >,
): VerificationRecord {
  const store = getStore();
  const record: VerificationRecord = {
    id: `ver-${Date.now()}-${crypto.randomBytes(3).toString("hex")}`,
    createdAt: new Date().toISOString(),
    status: "pending_review",
    reviewerName: null,
    reviewerNote: null,
    reviewedAt: null,
    ...input,
  };
  store.verifications.unshift(record);
  // Retain latest 100 verification records
  store.verifications = store.verifications.slice(0, 100);
  saveStore(store);
  return record;
}

export function updateVerificationDecision(
  id: string,
  decision: "approved" | "revision_requested" | "rejected",
  reviewerName: string,
  reviewerNote: string,
): VerificationRecord | null {
  const store = getStore();
  const rec = store.verifications.find((v) => v.id === id);
  if (!rec) return null;
  rec.status = decision;
  rec.reviewerName = reviewerName.trim().slice(0, 120) || "Engineer";
  rec.reviewerNote = reviewerNote.trim().slice(0, 1000) || null;
  rec.reviewedAt = new Date().toISOString();
  saveStore(store);
  return rec;
}
