import type { SimulationOutput } from "../core/engine";

interface BattleArenaProps {
  output: SimulationOutput;
}

function ScoreBar({
  label,
  value,
  barClass,
}: {
  label: string;
  value: number;
  barClass: string;
}) {
  const pct = Math.min(100, Math.max(0, value * 100));
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between text-xs">
        <span className="font-medium text-slate-600">{label}</span>
        <span className="font-mono tabular-nums font-semibold text-slate-900">
          {value.toFixed(2)}
        </span>
      </div>
      <div className="h-2 w-full bg-slate-100 rounded-xs overflow-hidden">
        <div
          className={`h-full ${barClass} transition-transform duration-200 origin-left`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

export function BattleArena({ output }: BattleArenaProps) {
  const winner = output.winner;
  const proposerTurns = output.transcript.filter((m) => m.speaker === "Proposer");
  const criticTurns = output.transcript.filter((m) => m.speaker === "Critic");
  const judgeTurns = output.transcript.filter((m) => m.speaker === "Judge");

  return (
    <section
      aria-labelledby="battle-heading"
      className="bg-white border border-slate-200 rounded-md p-6"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2 pb-4 border-b border-slate-200">
        <div>
          <h2 id="battle-heading" className="text-lg font-semibold text-slate-900">
            Adversarial Battle Log
          </h2>
          <p className="text-sm text-slate-600 mt-0.5">{output.stopReason}</p>
        </div>
        <div className="text-xs font-mono tabular-nums text-slate-500">
          {output.useCritic ? "Two-agent MatDuel" : "Single-agent baseline"} ·{" "}
          {output.roundsCompleted} round{output.roundsCompleted === 1 ? "" : "s"} ·{" "}
          seed {output.seed}
        </div>
      </div>

      {/* Live score bars for weight, cost, and risk survival */}
      {winner && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 py-5 border-b border-slate-200">
          <ScoreBar
            label={`Weight score (${winner.material.name})`}
            value={winner.nMass}
            barClass="bg-blue-700"
          />
          <ScoreBar
            label={`Cost score (INR ${Math.round(winner.cost.totalCostInr).toLocaleString()})`}
            value={winner.nCost}
            barClass="bg-slate-800"
          />
          <ScoreBar
            label={`Risk survival (Surv)`}
            value={winner.surv}
            barClass={winner.surv >= 0.8 ? "bg-emerald-700" : "bg-rose-700"}
          />
        </div>
      )}

      {/* Split-screen Proposer vs Critic */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 pt-5">
        <div className="flex flex-col gap-3">
          <div className="flex items-baseline justify-between pb-2 border-b border-blue-200">
            <h3 className="text-sm font-semibold text-blue-800">
              Proposer Agent
            </h3>
            <span className="text-xs text-slate-500">
              {proposerTurns.length} turn{proposerTurns.length === 1 ? "" : "s"}
            </span>
          </div>
          {proposerTurns.map((msg, i) => (
            <article
              key={`p-${i}`}
              className="p-4 bg-slate-50 border border-slate-200 rounded"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs text-slate-500 mb-1.5">
                <span className="font-semibold text-slate-900">
                  Round {msg.roundNum} · {msg.headline}
                </span>
                <span className="font-mono tabular-nums">
                  Score {msg.scoreAfter.toFixed(3)} · Surv {msg.survAfter.toFixed(3)}
                </span>
              </div>
              <p className="text-sm text-slate-700 leading-relaxed">
                {msg.message}
              </p>
              <p className="mt-2 text-xs font-mono text-slate-500">
                Evidence: {msg.evidence}
              </p>
            </article>
          ))}
        </div>

        <div className="flex flex-col gap-3">
          <div className="flex items-baseline justify-between pb-2 border-b border-rose-200">
            <h3 className="text-sm font-semibold text-rose-800">
              Critic Agent
            </h3>
            <span className="text-xs text-slate-500">
              {criticTurns.length} challenge{criticTurns.length === 1 ? "" : "s"}
            </span>
          </div>
          {criticTurns.length === 0 ? (
            <div className="p-4 bg-slate-50 border border-slate-200 rounded text-sm text-slate-600">
              {output.useCritic
                ? "No flaw challenge required — the leading material satisfied the survival threshold with no active high-risk rules."
                : "Critic loop is disabled in single-agent baseline mode. Uncheck the baseline toggle to activate adversarial checks."}
            </div>
          ) : (
            criticTurns.map((msg, i) => (
              <article
                key={`c-${i}`}
                className="p-4 bg-rose-50/50 border border-rose-200 rounded"
              >
                <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs text-rose-800 mb-1.5">
                  <span className="font-semibold">
                    Round {msg.roundNum} · {msg.headline}
                  </span>
                  <span className="font-mono tabular-nums">
                    Target: {msg.targetMaterial}
                  </span>
                </div>
                <p className="text-sm text-slate-800 leading-relaxed">
                  {msg.message}
                </p>
                <p className="mt-2 text-xs font-mono text-rose-900/80">
                  Evidence: {msg.evidence}
                </p>
              </article>
            ))
          )}
        </div>
      </div>

      {/* Judge rulings */}
      {judgeTurns.length > 0 && (
        <div className="mt-5 pt-4 border-t border-slate-200 flex flex-col gap-2">
          {judgeTurns.map((j, i) => (
            <div
              key={`j-${i}`}
              className="px-4 py-3 bg-slate-100 border border-slate-200 rounded flex flex-wrap items-baseline justify-between gap-2 text-sm"
            >
              <div>
                <span className="font-semibold text-slate-900">
                  Judge Ruling (Round {j.roundNum}):{" "}
                </span>
                <span className="text-slate-700">{j.message}</span>
              </div>
              <span className="text-xs font-mono tabular-nums text-slate-600">
                {j.evidence}
              </span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
