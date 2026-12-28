/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useMemo, useState } from "react";
import { BattleArena } from "./components/BattleArena";
import { BenchmarkView } from "./components/BenchmarkView";
import { ChartsPanel } from "./components/ChartsPanel";
import { GeminiBattlePanel } from "./components/GeminiBattlePanel";
import { GeminiDashboardView } from "./components/GeminiDashboardView";
import { MachineFaultView } from "./components/MachineFaultView";
import { PythonFilesView } from "./components/PythonFilesView";
import { ResultsTable } from "./components/ResultsTable";
import { SpecSidebar } from "./components/SpecSidebar";
import { WorkplaceSafetyView } from "./components/WorkplaceSafetyView";
import {
  DEFAULT_MC_RUNS,
  DEFAULT_RANDOM_SEED,
  DISCLAIMER_TEXT,
  PART_PRESETS,
  type PartSpec,
} from "./core/config";
import { CRITIC_RULES, MATERIALS } from "./core/data";
import { runMatDuel } from "./core/engine";

type ActiveTab =
  | "simulation"
  | "faults"
  | "safety"
  | "gemini"
  | "benchmark"
  | "files";

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("simulation");
  const [spec, setSpec] = useState<PartSpec>(PART_PRESETS["battery tray"]);
  const [nMcRuns, setNMcRuns] = useState<number>(DEFAULT_MC_RUNS);
  const [seed, setSeed] = useState<number>(DEFAULT_RANDOM_SEED);
  const [baselineOnly, setBaselineOnly] = useState<boolean>(false);
  const [runCounter, setRunCounter] = useState<number>(0);
  const [verificationRefresh, setVerificationRefresh] = useState<number>(0);

  const handleVerificationUpdated = () => {
    setVerificationRefresh((c) => c + 1);
  };

  const output = useMemo(() => {
    void runCounter;
    return runMatDuel(MATERIALS, CRITIC_RULES, spec, {
      useCritic: !baselineOnly,
      nMcRuns,
      seed,
    });
  }, [spec, baselineOnly, nMcRuns, seed, runCounter]);

  const handleSelectPreset = (partType: string) => {
    const preset = PART_PRESETS[partType];
    if (preset) setSpec({ ...preset });
  };

  const handlePatchSpec = (patch: Partial<PartSpec>) => {
    setSpec((prev) => ({ ...prev, ...patch }));
  };

  const winner = output.winner;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex flex-col">
      {/* Top Bar Contract: 3 clean single-line zones */}
      <header className="bg-white border-b border-slate-200 px-4 sm:px-6 h-14 flex items-center justify-between gap-3 sm:gap-8 shrink-0">
        <button
          type="button"
          onClick={() => setActiveTab("simulation")}
          className="text-base sm:text-lg font-bold tracking-tight text-slate-900 whitespace-nowrap shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 rounded"
        >
          MatDuel
        </button>

        <nav
          aria-label="Primary navigation"
          className="flex items-center gap-3 sm:gap-5 text-xs sm:text-sm font-medium overflow-x-auto min-w-0"
        >
          {(
            [
              { id: "simulation", label: "Simulation", shortLabel: "Duel" },
              { id: "faults", label: "Faults", shortLabel: "Faults" },
              { id: "safety", label: "Safety", shortLabel: "Safety" },
              { id: "gemini", label: "Gemini Hub", shortLabel: "Gemini" },
              { id: "benchmark", label: "Benchmark", shortLabel: "Eval" },
              { id: "files", label: "Python Files", shortLabel: "Code" },
            ] as const
          ).map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setActiveTab(item.id)}
              className={`whitespace-nowrap shrink-0 py-1 border-b-2 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 rounded-xs ${
                activeTab === item.id
                  ? "border-blue-700 text-slate-900"
                  : "border-transparent text-slate-600 hover:text-slate-900"
              }`}
            >
              <span className="hidden md:inline">{item.label}</span>
              <span className="md:hidden">{item.shortLabel}</span>
            </button>
          ))}
        </nav>

        <div className="hidden sm:flex items-center shrink-0">
          <button
            type="button"
            onClick={() => {
              setActiveTab("simulation");
              setRunCounter((c) => c + 1);
            }}
            className="h-9 px-4 bg-blue-700 hover:bg-blue-800 text-white text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:ring-offset-2"
          >
            Run Simulation
          </button>
        </div>
      </header>

      {/* Mandatory safety disclaimer strip */}
      <div
        role="note"
        className="bg-amber-50 border-b border-amber-200 px-6 py-2 text-xs text-amber-950 flex flex-wrap items-center justify-between gap-2"
      >
        <span className="font-medium">{DISCLAIMER_TEXT}</span>
        <span className="text-amber-900/80">
          Default material values and costs are textbook placeholders.
        </span>
      </div>

      {/* Main Content */}
      <main className="flex-1 w-full max-w-[1440px] mx-auto px-4 sm:px-6 py-6">
        {activeTab === "simulation" && (
          <div className="flex flex-col lg:flex-row gap-6 items-start">
            <SpecSidebar
              spec={spec}
              materials={MATERIALS}
              nMcRuns={nMcRuns}
              seed={seed}
              baselineOnly={baselineOnly}
              onSelectPreset={handleSelectPreset}
              onChangeSpec={handlePatchSpec}
              onChangeMcRuns={setNMcRuns}
              onChangeSeed={setSeed}
              onToggleBaseline={setBaselineOnly}
              onRun={() => setRunCounter((c) => c + 1)}
            />

            <div className="flex-1 min-w-0 w-full flex flex-col gap-6">
              {/* Summary KPI strip */}
              <section
                aria-label="Simulation summary"
                className="bg-white border border-slate-200 rounded-md p-5 grid grid-cols-2 lg:grid-cols-4 gap-6"
              >
                <div>
                  <p className="text-xs font-medium text-slate-500">
                    Recommended material
                  </p>
                  <p className="mt-1 text-xl font-semibold text-slate-900 truncate">
                    {winner ? winner.material.name : "None feasible"}
                  </p>
                  <p className="text-xs text-slate-500 mt-0.5">
                    {output.spec.partType} · joined to {output.spec.joinedTo}
                  </p>
                </div>

                <div>
                  <p className="text-xs font-medium text-slate-500">
                    Final score
                  </p>
                  <p className="mt-1 text-2xl font-mono tabular-nums font-semibold text-slate-900">
                    {winner ? winner.score.toFixed(3) : "0.000"}
                  </p>
                  <p className="text-xs font-mono tabular-nums text-slate-500 mt-0.5">
                    Rel {winner ? winner.reliability.reliability.toFixed(3) : "0.000"} · Surv{" "}
                    {winner ? winner.surv.toFixed(3) : "0.000"}
                  </p>
                </div>

                <div>
                  <p className="text-xs font-medium text-slate-500">
                    P(best) confidence
                  </p>
                  <p className="mt-1 text-2xl font-mono tabular-nums font-semibold text-blue-800">
                    {winner ? `${(winner.pBest * 100).toFixed(1)}%` : "0.0%"}
                  </p>
                  <p className="text-xs font-mono tabular-nums text-slate-500 mt-0.5">
                    {nMcRuns.toLocaleString()} Dirichlet MC runs
                  </p>
                </div>

                <div>
                  <p className="text-xs font-medium text-slate-500">
                    Mass & total cost
                  </p>
                  <p className="mt-1 text-2xl font-mono tabular-nums font-semibold text-slate-900">
                    {winner ? `${winner.massKg.toFixed(1)} kg` : "—"}
                  </p>
                  <p className="text-xs font-mono tabular-nums text-slate-500 mt-0.5">
                    {winner
                      ? `INR ${Math.round(winner.cost.totalCostInr).toLocaleString()} · t=${winner.thicknessMm.toFixed(2)} mm · FoS ${winner.factorOfSafety !== null ? winner.factorOfSafety.toFixed(2) : "∞"}`
                      : "Relax constraints"}
                  </p>
                </div>
              </section>

              <GeminiBattlePanel
                spec={spec}
                nMcRuns={nMcRuns}
                seed={seed}
                onVerificationUpdated={handleVerificationUpdated}
              />

              <BattleArena output={output} />
              <ResultsTable output={output} />
              <ChartsPanel output={output} />
            </div>
          </div>
        )}

        {activeTab === "faults" && (
          <MachineFaultView onVerificationUpdated={handleVerificationUpdated} />
        )}
        {activeTab === "safety" && (
          <WorkplaceSafetyView onVerificationUpdated={handleVerificationUpdated} />
        )}
        {activeTab === "gemini" && (
          <GeminiDashboardView refreshSignal={verificationRefresh} />
        )}
        {activeTab === "benchmark" && <BenchmarkView seed={seed} />}
        {activeTab === "files" && <PythonFilesView />}
      </main>

      <footer className="border-t border-slate-200 bg-white px-6 py-4 text-xs text-slate-500 flex flex-wrap items-center justify-between gap-2">
        <span>MatDuel · Two-agent adversarial automotive material screening</span>
        <span>Deterministic physics engine · Server-side Google Gemini API</span>
      </footer>
    </div>
  );
}
