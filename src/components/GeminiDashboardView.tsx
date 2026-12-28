import { RefreshCw, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

interface RolePresence {
  configured: boolean;
  keyEnvSource: string;
}

interface ModuleStats {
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

interface StatusPayload {
  connected: boolean;
  model: string;
  maxOutputTokens: number;
  roles: Record<string, RolePresence>;
  dayKey: string;
  lastSuccessfulRequestAt: string | null;
  lastError: { at: string; module: string; message: string } | null;
  budget: {
    dailyTokenBudget: number;
    dailyRequestBudget: number;
    equalAllocation: boolean;
    maxDebateRounds: number;
  };
  totals: {
    requests: number;
    cacheHits: number;
    errors: number;
    inputTokens: number;
    outputTokens: number;
    thoughtTokens: number;
    totalTokens: number;
    remainingRequests: number;
    remainingTokens: number;
    cachedEntries: number;
  };
}

interface VerificationItem {
  id: string;
  createdAt: string;
  module: string;
  title: string;
  summary: string;
  status: string;
  reviewerName: string | null;
  reviewerNote: string | null;
  reviewedAt: string | null;
  payloadPreview: string;
}

interface GeminiDashboardViewProps {
  refreshSignal: number;
}

export function GeminiDashboardView({
  refreshSignal,
}: GeminiDashboardViewProps) {
  const [status, setStatus] = useState<StatusPayload | null>(null);
  const [modules, setModules] = useState<Record<string, ModuleStats>>({});
  const [verifications, setVerifications] = useState<VerificationItem[]>([]);
  const [tokenBudgetDraft, setTokenBudgetDraft] = useState("250000");
  const [reqBudgetDraft, setReqBudgetDraft] = useState("150");
  const [equalAlloc, setEqualAlloc] = useState(true);
  const [message, setMessage] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [sRes, uRes, vRes] = await Promise.all([
        fetch("/api/gemini/status"),
        fetch("/api/usage"),
        fetch("/api/verifications"),
      ]);
      if (sRes.ok) {
        const s = (await sRes.json()) as StatusPayload;
        setStatus(s);
        setTokenBudgetDraft(String(s.budget.dailyTokenBudget));
        setReqBudgetDraft(String(s.budget.dailyRequestBudget));
        setEqualAlloc(s.budget.equalAllocation);
      }
      if (uRes.ok) {
        const u = (await uRes.json()) as {
          modules: Record<string, ModuleStats>;
        };
        setModules(u.modules);
      }
      if (vRes.ok) {
        const v = (await vRes.json()) as { items: VerificationItem[] };
        setVerifications(v.items);
      }
    } catch {
      setMessage("Unable to fetch backend Gemini telemetry.");
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll, refreshSignal]);

  const handleSaveBudget = async () => {
    setMessage(null);
    const resp = await fetch("/api/usage/budget", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        dailyTokenBudget: Number(tokenBudgetDraft),
        dailyRequestBudget: Number(reqBudgetDraft),
        equalAllocation: equalAlloc,
      }),
    });
    if (resp.ok) {
      setMessage("Updated daily Gemini budget settings.");
      void loadAll();
    }
  };

  const handleClearCache = async () => {
    const resp = await fetch("/api/cache/clear", { method: "POST" });
    if (resp.ok) {
      const json = (await resp.json()) as { clearedEntries: number };
      setMessage(`Cleared ${json.clearedEntries} cached response entries.`);
      void loadAll();
    }
  };

  const handleVerify = async (
    id: string,
    decision: "approved" | "revision_requested" | "rejected",
  ) => {
    await fetch(`/api/verifications/${encodeURIComponent(id)}/decide`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        decision,
        reviewerName: "Dashboard Reviewer",
        reviewerNote: `Reviewed from Gemini Hub (${decision}).`,
      }),
    });
    void loadAll();
  };

  const chartData = Object.entries(modules).map(([role, stats]) => ({
    module: role.replace("_", " "),
    inputTokens: stats.inputTokens,
    outputTokens: stats.outputTokens,
  }));

  return (
    <section className="flex flex-col gap-6">
      <div className="bg-white border border-slate-200 rounded-md p-6 flex flex-col gap-5">
        <div className="flex flex-wrap items-baseline justify-between gap-3 border-b border-slate-200 pb-4">
          <div>
            <h1 className="text-xl font-semibold text-slate-900">
              Gemini Integration & Usage Dashboard
            </h1>
            <p className="text-xs text-slate-600 mt-0.5">
              Genuine backend-reported API connection status, token consumption, cache metrics, budgets, and human verification queue.
            </p>
          </div>
          <button
            type="button"
            onClick={loadAll}
            className="inline-flex items-center gap-1.5 h-8 px-3 border border-slate-300 rounded text-xs font-medium text-slate-800 hover:bg-slate-50"
          >
            <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
            Refresh
          </button>
        </div>

        {status && (
          <>
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-5">
              <div>
                <p className="text-xs text-slate-500">Connection status</p>
                <p
                  className={`mt-1 text-lg font-semibold ${
                    status.connected ? "text-emerald-800" : "text-rose-800"
                  }`}
                >
                  {status.connected ? "Connected" : "Key missing"}
                </p>
                <p className="text-[11px] font-mono text-slate-500 mt-0.5">
                  Model: {status.model}
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Requests completed</p>
                <p className="mt-1 text-2xl font-mono tabular-nums font-semibold text-slate-900">
                  {status.totals.requests}
                </p>
                <p className="text-[11px] font-mono text-slate-500 mt-0.5">
                  {status.totals.remainingRequests} remaining · {status.totals.errors} errors
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Tokens used ({status.dayKey})</p>
                <p className="mt-1 text-2xl font-mono tabular-nums font-semibold text-slate-900">
                  {status.totals.totalTokens.toLocaleString()}
                </p>
                <p className="text-[11px] font-mono text-slate-500 mt-0.5">
                  In {status.totals.inputTokens.toLocaleString()} · Out{" "}
                  {status.totals.outputTokens.toLocaleString()}
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Budget & cache</p>
                <p className="mt-1 text-2xl font-mono tabular-nums font-semibold text-blue-800">
                  {status.totals.remainingTokens.toLocaleString()}
                </p>
                <p className="text-[11px] font-mono text-slate-500 mt-0.5">
                  {status.totals.cachedEntries} cached · {status.totals.cacheHits} hits
                </p>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-4 border-t border-slate-200 text-xs">
              {Object.entries(status.roles).map(([role, info]) => (
                <div
                  key={role}
                  className="p-3 bg-slate-50 border border-slate-200 rounded"
                >
                  <p className="font-semibold text-slate-900">
                    {role.replace("_", " ")}
                  </p>
                  <p className="text-slate-600 mt-0.5 font-mono text-[11px]">
                    {info.configured ? `Ready (${info.keyEnvSource})` : "Unconfigured"}
                  </p>
                </div>
              ))}
            </div>

            <div className="text-xs text-slate-600 flex flex-wrap items-center justify-between gap-2">
              <span>
                Last successful request:{" "}
                <span className="font-mono text-slate-900">
                  {status.lastSuccessfulRequestAt ?? "None yet"}
                </span>
              </span>
              {status.lastError && (
                <span className="text-rose-800 font-mono">
                  Last error ({status.lastError.module}): {status.lastError.message}
                </span>
              )}
            </div>
          </>
        )}

        {/* Budget controls & Chart */}
        <div className="grid grid-cols-1 lg:grid-cols-[320px_1fr] gap-6 pt-4 border-t border-slate-200">
          <div className="flex flex-col gap-3">
            <h2 className="text-sm font-semibold text-slate-900">
              Budget & Cache Controls
            </h2>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              Daily token budget
              <input
                type="number"
                value={tokenBudgetDraft}
                onChange={(e) => setTokenBudgetDraft(e.target.value)}
                className="h-8 px-2.5 font-mono border border-slate-300 rounded text-xs"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-700">
              Daily request budget
              <input
                type="number"
                value={reqBudgetDraft}
                onChange={(e) => setReqBudgetDraft(e.target.value)}
                className="h-8 px-2.5 font-mono border border-slate-300 rounded text-xs"
              />
            </label>
            <label className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={equalAlloc}
                onChange={(e) => setEqualAlloc(e.target.checked)}
                className="h-3.5 w-3.5 accent-blue-700"
              />
              Equal per-module token allocation (25% each)
            </label>
            <div className="flex items-center gap-2 pt-1">
              <button
                type="button"
                onClick={handleSaveBudget}
                className="h-8 px-3 bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium rounded"
              >
                Save budgets
              </button>
              <button
                type="button"
                onClick={handleClearCache}
                className="inline-flex items-center gap-1.5 h-8 px-3 border border-slate-300 rounded text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                Clear cache
              </button>
            </div>
            {message && (
              <p className="text-xs text-emerald-800">{message}</p>
            )}
          </div>

          <div className="h-[240px] w-full">
            <h2 className="text-sm font-semibold text-slate-900 mb-2">
              Module-wise Token Consumption
            </h2>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 4, right: 16, left: 0, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="module" tick={{ fontSize: 11, fill: "#475569" }} />
                <YAxis tick={{ fontSize: 11, fill: "#475569" }} />
                <Tooltip />
                <Legend
                  verticalAlign="top"
                  align="right"
                  wrapperStyle={{ fontSize: 11, paddingBottom: 6 }}
                />
                <Bar dataKey="inputTokens" name="Input tokens" fill="#1d4ed8" radius={[2, 2, 0, 0]} />
                <Bar dataKey="outputTokens" name="Output tokens" fill="#047857" radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Human Verification Queue */}
      <div className="bg-white border border-slate-200 rounded-md p-6">
        <h2 className="text-lg font-semibold text-slate-900 mb-1">
          Human Verification Queue
        </h2>
        <p className="text-xs text-slate-600 mb-4">
          Every Gemini material debate, machine fault report, and workplace safety review enters this queue awaiting qualified human sign-off.
        </p>

        {verifications.length === 0 ? (
          <div className="p-5 bg-slate-50 border border-slate-200 rounded text-sm text-slate-600">
            No items awaiting review yet. Run a live Gemini debate, machine fault diagnosis, or safety review to populate this queue.
          </div>
        ) : (
          <div className="overflow-x-auto border border-slate-200 rounded">
            <table className="w-full text-left border-collapse text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
                <tr>
                  <th className="py-2 px-3">Module</th>
                  <th className="py-2 px-3">Item</th>
                  <th className="py-2 px-3">Summary</th>
                  <th className="py-2 px-3 whitespace-nowrap">Status</th>
                  <th className="py-2 px-3 whitespace-nowrap">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {verifications.map((item) => (
                  <tr key={item.id} className="hover:bg-slate-50 align-top">
                    <td className="py-2.5 px-3 font-mono text-slate-700 whitespace-nowrap">
                      {item.module}
                    </td>
                    <td className="py-2.5 px-3 font-medium text-slate-900 max-w-[260px]">
                      <div>{item.title}</div>
                      <div className="text-[11px] font-mono text-slate-500 mt-0.5 break-words">
                        {item.payloadPreview}
                      </div>
                    </td>
                    <td className="py-2.5 px-3 text-slate-700 max-w-[340px]">
                      <p className="line-clamp-3 leading-relaxed">{item.summary}</p>
                    </td>
                    <td className="py-2.5 px-3 font-mono whitespace-nowrap text-slate-800">
                      <div>{item.status.replace("_", " ")}</div>
                      {item.reviewerName && (
                        <div className="text-[11px] font-sans text-slate-500 mt-0.5">
                          by {item.reviewerName}
                        </div>
                      )}
                    </td>
                    <td className="py-2.5 px-3 whitespace-nowrap">
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => handleVerify(item.id, "approved")}
                          className="h-7 px-2 bg-emerald-700 hover:bg-emerald-800 text-white text-[11px] rounded"
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          onClick={() => handleVerify(item.id, "rejected")}
                          className="h-7 px-2 bg-rose-700 hover:bg-rose-800 text-white text-[11px] rounded"
                        >
                          Reject
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
