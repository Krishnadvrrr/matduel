import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { SimulationOutput } from "../core/engine";

interface ChartsPanelProps {
  output: SimulationOutput;
}

export function ChartsPanel({ output }: ChartsPanelProps) {
  const scatterPareto = output.evaluations
    .filter((e) => e.isPareto)
    .sort((a, b) => a.massKg - b.massKg)
    .map((e) => ({
      name: e.material.name,
      mass: Number(e.massKg.toFixed(2)),
      cost: Math.round(e.cost.totalCostInr),
      verdict: e.verdict,
    }));

  const scatterDominated = output.evaluations
    .filter((e) => !e.isPareto)
    .map((e) => ({
      name: e.material.name,
      mass: Number(e.massKg.toFixed(2)),
      cost: Math.round(e.cost.totalCostInr),
      verdict: e.verdict,
    }));

  const pBestData = output.evaluations.map((e) => ({
    name: e.material.name,
    shortName: e.material.name.replace("high-strength steel", "HSS").replace("titanium Ti-6Al-4V", "Ti-6Al-4V").replace("aluminium ", "Al "),
    pBest: Number((e.pBest * 100).toFixed(1)),
    verdict: e.verdict,
  }));

  return (
    <section
      aria-label="Engineering trade-off and uncertainty charts"
      className="grid grid-cols-1 xl:grid-cols-2 gap-6"
    >
      {/* Mass vs Cost Pareto scatter */}
      <div className="bg-white border border-slate-200 rounded-md p-5">
        <div className="mb-3">
          <h3 className="text-sm font-semibold text-slate-900">
            Mass vs Cost with Pareto Front
          </h3>
          <p className="text-xs text-slate-500">
            Non-dominated frontier candidates highlighted in cobalt blue.
          </p>
        </div>
        <div className="h-[280px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ScatterChart margin={{ top: 10, right: 20, bottom: 20, left: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis
                type="number"
                dataKey="mass"
                name="Mass"
                unit=" kg"
                tick={{ fontSize: 11, fill: "#475569" }}
                label={{
                  value: "Mass (kg)",
                  position: "insideBottom",
                  offset: -12,
                  fontSize: 11,
                  fill: "#475569",
                }}
              />
              <YAxis
                type="number"
                dataKey="cost"
                name="Cost"
                tickFormatter={(v) => `${(v / 1000).toFixed(0)}k`}
                tick={{ fontSize: 11, fill: "#475569" }}
                label={{
                  value: "Cost (INR)",
                  angle: -90,
                  position: "insideLeft",
                  fontSize: 11,
                  fill: "#475569",
                }}
              />
              <Tooltip
                cursor={{ strokeDasharray: "3 3" }}
                formatter={(value: unknown, name: unknown) => [
                  name === "Cost"
                    ? `INR ${Number(value).toLocaleString()}`
                    : `${value} kg`,
                  String(name),
                ]}
                content={({ active, payload }) => {
                  if (!active || !payload?.length) return null;
                  const pt = payload[0].payload as {
                    name: string;
                    mass: number;
                    cost: number;
                    verdict: string;
                  };
                  return (
                    <div className="bg-white border border-slate-300 rounded px-3 py-2 text-xs shadow-sm">
                      <p className="font-semibold text-slate-900">{pt.name}</p>
                      <p className="font-mono tabular-nums text-slate-700">
                        Mass: {pt.mass.toFixed(2)} kg
                      </p>
                      <p className="font-mono tabular-nums text-slate-700">
                        Cost: INR {pt.cost.toLocaleString()}
                      </p>
                      <p className="text-slate-500">{pt.verdict}</p>
                    </div>
                  );
                }}
              />
              <Legend
                verticalAlign="top"
                align="right"
                wrapperStyle={{ fontSize: 11, paddingBottom: 8 }}
              />
              <Scatter
                name="Pareto Front"
                data={scatterPareto}
                fill="#1d4ed8"
                line={{ stroke: "#1d4ed8", strokeWidth: 2, strokeDasharray: "4 4" }}
              />
              <Scatter name="Dominated" data={scatterDominated} fill="#94a3b8" />
            </ScatterChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* P(best) bar chart */}
      <div className="bg-white border border-slate-200 rounded-md p-5">
        <div className="mb-3">
          <h3 className="text-sm font-semibold text-slate-900">
            P(best) Confidence ({output.nMcRuns.toLocaleString()} MC runs)
          </h3>
          <p className="text-xs text-slate-500">
            Share of Dirichlet weight and material-property trials won by each candidate.
          </p>
        </div>
        <div className="h-[280px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={pBestData}
              margin={{ top: 10, right: 16, bottom: 28, left: 0 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
              <XAxis
                dataKey="shortName"
                tick={{ fontSize: 10, fill: "#475569" }}
                interval={0}
                angle={-22}
                textAnchor="end"
              />
              <YAxis
                unit="%"
                domain={[0, 100]}
                tick={{ fontSize: 11, fill: "#475569" }}
              />
              <Tooltip
                formatter={(value: unknown) => [`${Number(value).toFixed(1)}%`, "P(best)"]}
                labelFormatter={(_, payload) =>
                  (payload?.[0]?.payload as { name?: string })?.name ?? ""
                }
              />
              <Bar dataKey="pBest" radius={[2, 2, 0, 0]}>
                {pBestData.map((entry) => (
                  <Cell
                    key={entry.name}
                    fill={
                      entry.verdict === "Recommended"
                        ? "#047857"
                        : entry.verdict === "Rejected"
                          ? "#cbd5e1"
                          : "#1d4ed8"
                    }
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Monte Carlo strength vs load histogram */}
      <div className="xl:col-span-2 bg-white border border-slate-200 rounded-md p-5">
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              Monte Carlo Strength vs Applied Stress —{" "}
              {output.winner ? output.winner.material.name : "No feasible winner"}
            </h3>
            <p className="text-xs text-slate-500">
              Distribution overlap indicates structural failure probability Pf (FORM and MC shown in shortlist table).
            </p>
          </div>
          {output.winner && (
            <div className="text-xs font-mono tabular-nums text-slate-600">
              mu_R = {output.winner.reliability.muR.toFixed(1)} MPa · mu_S ={" "}
              {output.winner.reliability.muS.toFixed(1)} MPa · beta ={" "}
              {Number.isFinite(output.winner.reliability.beta)
                ? output.winner.reliability.beta.toFixed(2)
                : "inf"}
            </div>
          )}
        </div>
        {output.histogramBins.length === 0 ? (
          <div className="h-[220px] flex items-center justify-center bg-slate-50 border border-slate-200 rounded text-sm text-slate-600">
            No feasible candidate available. Increase max mass or max cost limits to inspect stress-strength overlap.
          </div>
        ) : (
          <div className="h-[260px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart
                data={output.histogramBins}
                margin={{ top: 10, right: 20, bottom: 18, left: 0 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis
                  dataKey="rangeLabel"
                  tick={{ fontSize: 10, fill: "#475569" }}
                  label={{
                    value: "Stress / Strength (MPa)",
                    position: "insideBottom",
                    offset: -10,
                    fontSize: 11,
                    fill: "#475569",
                  }}
                />
                <YAxis tick={{ fontSize: 11, fill: "#475569" }} />
                <Tooltip
                  formatter={(v: unknown, name: unknown) => [String(v), String(name)]}
                  labelFormatter={(l) => `~${l} MPa`}
                />
                <Legend
                  verticalAlign="top"
                  align="right"
                  wrapperStyle={{ fontSize: 11, paddingBottom: 8 }}
                />
                <Bar
                  dataKey="loadCount"
                  name="Applied Stress S (MPa)"
                  fill="#be123c"
                  fillOpacity={0.7}
                  radius={[2, 2, 0, 0]}
                />
                <Bar
                  dataKey="strengthCount"
                  name="Joint Yield Strength R (MPa)"
                  fill="#047857"
                  fillOpacity={0.7}
                  radius={[2, 2, 0, 0]}
                />
                <Line
                  type="monotone"
                  dataKey="strengthCount"
                  stroke="#065f46"
                  dot={false}
                  strokeWidth={1.5}
                  legendType="none"
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </section>
  );
}
