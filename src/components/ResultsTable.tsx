import { Download } from "lucide-react";
import type { SimulationOutput } from "../core/engine";
import {
  resultsToCsv,
  resultsToMarkdown,
  triggerFileDownload,
} from "../core/report";

interface ResultsTableProps {
  output: SimulationOutput;
}

export function ResultsTable({ output }: ResultsTableProps) {
  const handleCsv = () => {
    triggerFileDownload(
      resultsToCsv(output),
      `matduel_${output.spec.partType.replace(/\s+/g, "_")}.csv`,
      "text/csv;charset=utf-8",
    );
  };

  const handleMd = () => {
    triggerFileDownload(
      resultsToMarkdown(output),
      `matduel_${output.spec.partType.replace(/\s+/g, "_")}.md`,
      "text/markdown;charset=utf-8",
    );
  };

  return (
    <section
      aria-labelledby="ranked-heading"
      className="bg-white border border-slate-200 rounded-md p-6 flex flex-col gap-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 id="ranked-heading" className="text-lg font-semibold text-slate-900">
            Final Ranked Shortlist
          </h2>
          <p className="text-sm text-slate-600 mt-0.5">
            All rows include textbook placeholder properties. Cost in INR includes scrap, tooling amortization, joining, expected repair, and applied mitigations.
          </p>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={handleCsv}
            className="inline-flex items-center gap-1.5 h-9 px-3.5 bg-white hover:bg-slate-50 border border-slate-300 rounded text-xs font-medium text-slate-800 transition-colors whitespace-nowrap"
          >
            <Download className="w-3.5 h-3.5" aria-hidden="true" />
            Download CSV
          </button>
          <button
            type="button"
            onClick={handleMd}
            className="inline-flex items-center gap-1.5 h-9 px-3.5 bg-slate-900 hover:bg-slate-800 rounded text-xs font-medium text-white transition-colors whitespace-nowrap"
          >
            <Download className="w-3.5 h-3.5" aria-hidden="true" />
            Download Markdown report
          </button>
        </div>
      </div>

      <div className="overflow-x-auto border border-slate-200 rounded">
        <table className="w-full text-left border-collapse text-[11px]">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold">
            <tr>
              <th className="py-2 px-1.5 whitespace-nowrap">#</th>
              <th className="py-2 px-2 whitespace-nowrap">Material</th>
              <th className="py-2 px-1.5 text-right whitespace-nowrap">t mm</th>
              <th className="py-2 px-1.5 text-right whitespace-nowrap">Mass kg</th>
              <th className="py-2 px-1.5 text-right whitespace-nowrap">Cost INR</th>
              <th className="py-2 px-1.5 text-right whitespace-nowrap">Ashby</th>
              <th className="py-2 px-1.5 text-right whitespace-nowrap">beta</th>
              <th className="py-2 px-1.5 text-right whitespace-nowrap">Pf FORM</th>
              <th className="py-2 px-1.5 text-right whitespace-nowrap">Pf MC</th>
              <th className="py-2 px-1.5 text-right whitespace-nowrap">Surv</th>
              <th className="py-2 px-1.5 text-right whitespace-nowrap">Score</th>
              <th className="py-2 px-1.5 text-right whitespace-nowrap">P(best)</th>
              <th className="py-2 px-2 whitespace-nowrap">Main risk</th>
              <th className="py-2 px-2 whitespace-nowrap">Verdict</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {output.evaluations.map((e, idx) => {
              const verdictColor =
                e.verdict === "Recommended"
                  ? "text-emerald-800 font-semibold"
                  : e.verdict === "Rejected"
                    ? "text-rose-800 font-semibold"
                    : "text-slate-700";
              return (
                <tr
                  key={e.material.name}
                  className={
                    e.verdict === "Recommended"
                      ? "bg-emerald-50/40"
                      : "hover:bg-slate-50"
                  }
                >
                  <td className="py-2 px-1.5 font-mono tabular-nums text-slate-500">
                    {idx + 1}
                  </td>
                  <td className="py-2 px-2 font-medium text-slate-900 whitespace-nowrap">
                    {e.material.name}
                  </td>
                  <td className="py-2 px-1.5 text-right font-mono tabular-nums text-slate-700">
                    {e.thicknessMm.toFixed(2)}
                  </td>
                  <td className="py-2 px-1.5 text-right font-mono tabular-nums text-slate-900">
                    {e.massKg.toFixed(1)}
                  </td>
                  <td className="py-2 px-1.5 text-right font-mono tabular-nums text-slate-900">
                    {Math.round(e.cost.totalCostInr).toLocaleString()}
                  </td>
                  <td className="py-2 px-1.5 text-right font-mono tabular-nums text-slate-600">
                    {e.ashbyIndex.toFixed(0)}
                  </td>
                  <td className="py-2 px-1.5 text-right font-mono tabular-nums text-slate-800">
                    {Number.isFinite(e.reliability.beta)
                      ? e.reliability.beta.toFixed(2)
                      : "inf"}
                  </td>
                  <td className="py-2 px-1.5 text-right font-mono tabular-nums text-slate-700">
                    {e.reliability.pfAnalytical.toExponential(1)}
                  </td>
                  <td className="py-2 px-1.5 text-right font-mono tabular-nums text-slate-700">
                    {e.reliability.pfMc.toExponential(1)}
                  </td>
                  <td className="py-2 px-1.5 text-right font-mono tabular-nums text-slate-900">
                    {e.surv.toFixed(3)}
                  </td>
                  <td className="py-2 px-1.5 text-right font-mono tabular-nums font-semibold text-slate-900">
                    {e.score.toFixed(3)}
                  </td>
                  <td className="py-2 px-1.5 text-right font-mono tabular-nums font-semibold text-blue-800">
                    {(e.pBest * 100).toFixed(1)}%
                  </td>
                  <td className="py-2 px-2 text-slate-700 max-w-[165px] leading-snug">
                    {e.mainRisk}
                  </td>
                  <td className={`py-2 px-2 whitespace-nowrap ${verdictColor}`}>
                    {e.verdict}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Why not the others */}
      <div className="pt-2 border-t border-slate-200">
        <h3 className="text-sm font-semibold text-slate-900 mb-3">
          Why Not the Others
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-x-8 gap-y-2.5">
          {output.whyNotOthers.map((item) => (
            <div
              key={item.material}
              className="py-2 border-b border-slate-100 text-sm flex flex-col gap-0.5"
            >
              <div className="flex items-baseline gap-2">
                <span className="font-semibold text-slate-900">
                  {item.material}
                </span>
                <span className="text-slate-400" aria-hidden="true">
                  ·
                </span>
                <span
                  className={
                    item.verdict === "Rejected"
                      ? "text-xs font-medium text-rose-700"
                      : "text-xs font-medium text-slate-500"
                  }
                >
                  {item.verdict}
                </span>
              </div>
              <p className="text-xs text-slate-600 leading-relaxed">
                {item.reason}
              </p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
