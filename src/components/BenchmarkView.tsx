import { useMemo } from "react";
import { BENCHMARK_CASES, CRITIC_RULES, MATERIALS } from "../core/data";
import { runBenchmarkSuite } from "../core/engine";

interface BenchmarkViewProps {
  seed: number;
}

export function BenchmarkView({ seed }: BenchmarkViewProps) {
  const { rows, singleHits, duelHits } = useMemo(
    () => runBenchmarkSuite(MATERIALS, CRITIC_RULES, BENCHMARK_CASES, 600, seed),
    [seed],
  );
  const total = rows.length;

  return (
    <section className="flex flex-col gap-6">
      <div className="bg-white border border-slate-200 rounded-md p-6">
        <div className="flex flex-wrap items-baseline justify-between gap-4 pb-5 border-b border-slate-200">
          <div>
            <h1 className="text-xl font-semibold text-slate-900">
              10-Case Benchmark Evaluation
            </h1>
            <p className="text-sm text-slate-600 mt-1">
              Compares single-agent baseline (no critic penalties) against the two-agent MatDuel loop across 10 hand-written automotive scenarios from data/benchmark_cases.csv.
            </p>
          </div>
          <span className="text-xs font-mono text-slate-500">
            seed = {seed} · placeholder expected labels
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-6 py-5 border-b border-slate-200">
          <div>
            <p className="text-xs font-medium text-slate-500">
              Single-agent baseline accuracy
            </p>
            <p className="mt-1 text-2xl font-mono tabular-nums font-semibold text-slate-900">
              {singleHits}/{total} ({((singleHits / total) * 100).toFixed(1)}%)
            </p>
          </div>
          <div>
            <p className="text-xs font-medium text-slate-500">
              Two-agent MatDuel accuracy
            </p>
            <p className="mt-1 text-2xl font-mono tabular-nums font-semibold text-emerald-800">
              {duelHits}/{total} ({((duelHits / total) * 100).toFixed(1)}%)
            </p>
          </div>
          <div>
            <p className="text-xs font-medium text-slate-500">
              Net adversarial delta
            </p>
            <p className="mt-1 text-2xl font-mono tabular-nums font-semibold text-blue-800">
              {duelHits - singleHits >= 0 ? "+" : ""}
              {(((duelHits - singleHits) / total) * 100).toFixed(1)} pp
            </p>
          </div>
        </div>

        <div className="mt-5 overflow-x-auto border border-slate-200 rounded">
          <table className="w-full text-left border-collapse text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
              <tr>
                <th className="py-2.5 px-3 whitespace-nowrap">Case</th>
                <th className="py-2.5 px-3">Scenario</th>
                <th className="py-2.5 px-3 whitespace-nowrap">Expected (placeholder)</th>
                <th className="py-2.5 px-3 whitespace-nowrap">Single-agent</th>
                <th className="py-2.5 px-3 whitespace-nowrap">Match</th>
                <th className="py-2.5 px-3 whitespace-nowrap">MatDuel (2-agent)</th>
                <th className="py-2.5 px-3 whitespace-nowrap">Match</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {rows.map((r) => (
                <tr key={r.caseId} className="hover:bg-slate-50">
                  <td className="py-2.5 px-3 font-mono font-semibold text-slate-900 whitespace-nowrap">
                    {r.caseId}
                  </td>
                  <td className="py-2.5 px-3 text-slate-700">{r.description}</td>
                  <td className="py-2.5 px-3 font-medium text-slate-900 whitespace-nowrap">
                    {r.expected}
                  </td>
                  <td className="py-2.5 px-3 text-slate-700 whitespace-nowrap">
                    {r.singlePick}
                  </td>
                  <td
                    className={`py-2.5 px-3 font-mono font-semibold whitespace-nowrap ${
                      r.singleOk ? "text-emerald-800" : "text-rose-700"
                    }`}
                  >
                    {r.singleOk ? "YES" : "NO"}
                  </td>
                  <td className="py-2.5 px-3 text-slate-900 font-medium whitespace-nowrap">
                    {r.duelPick}
                  </td>
                  <td
                    className={`py-2.5 px-3 font-mono font-semibold whitespace-nowrap ${
                      r.duelOk ? "text-emerald-800" : "text-rose-700"
                    }`}
                  >
                    {r.duelOk ? "YES" : "NO"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-4 text-xs text-slate-500">
          Equivalent CLI command: <code className="font-mono text-slate-800">python3 eval.py</code> — expected answers in <code className="font-mono text-slate-800">data/benchmark_cases.csv</code> are documented placeholders for hackathon demonstration.
        </p>
      </div>
    </section>
  );
}
