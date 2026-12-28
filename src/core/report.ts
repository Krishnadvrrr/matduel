import { DISCLAIMER_TEXT } from "./config";
import type { SimulationOutput } from "./engine";

export function resultsToCsv(output: SimulationOutput): string {
  const header = [
    "rank",
    "material",
    "thickness_mm",
    "mass_kg",
    "ashby_index",
    "cost_inr",
    "sigma_applied_MPa",
    "beta",
    "pf_analytical",
    "pf_mc",
    "reliability",
    "surv",
    "score",
    "p_best",
    "pareto",
    "main_risk",
    "mitigations",
    "verdict",
  ];
  const lines = [header.join(",")];
  output.evaluations.forEach((e, idx) => {
    const esc = (v: string) => `"${v.replace(/"/g, '""')}"`;
    lines.push(
      [
        String(idx + 1),
        esc(e.material.name),
        e.thicknessMm.toFixed(3),
        e.massKg.toFixed(3),
        e.ashbyIndex.toFixed(2),
        e.cost.totalCostInr.toFixed(2),
        e.sigmaAppliedMPa.toFixed(3),
        Number.isFinite(e.reliability.beta) ? e.reliability.beta.toFixed(4) : "inf",
        e.reliability.pfAnalytical.toExponential(6),
        e.reliability.pfMc.toExponential(6),
        e.reliability.reliability.toFixed(6),
        e.surv.toFixed(4),
        e.score.toFixed(4),
        e.pBest.toFixed(4),
        e.isPareto ? "Yes" : "No",
        esc(e.mainRisk),
        esc(e.appliedMitigations.join("; ") || "None"),
        e.verdict,
      ].join(","),
    );
  });
  return lines.join("\n");
}

export function resultsToMarkdown(output: SimulationOutput): string {
  const { spec } = output;
  const winnerName = output.winner?.material.name ?? "None (all rejected)";
  const lines = [
    `# MatDuel Screening Report — ${spec.partType}`,
    "",
    `> **${DISCLAIMER_TEXT}**`,
    "",
    "## Run Configuration",
    `- Mode: ${output.useCritic ? "Two-agent MatDuel loop" : "Single-agent baseline (no critic)"} (offline rule-based)`,
    `- Geometry: b = ${spec.bM.toFixed(2)} m, L = ${spec.lM.toFixed(2)} m`,
    `- Targets: Stiffness S = ${spec.stiffnessNM.toLocaleString()} N/m, Load F = ${spec.loadFN.toLocaleString()} N`,
    `- Constraints: Max mass = ${spec.maxMassKg.toFixed(1)} kg, Max cost = INR ${Math.round(spec.maxCostInr).toLocaleString()}`,
    `- Joined to: ${spec.joinedTo} | Annual volume: ${spec.annualVolume.toLocaleString()}`,
    `- Weights: weight=${spec.wWeight.toFixed(2)}, cost=${spec.wCost.toFixed(2)}, repair=${spec.wRepair.toFixed(2)}`,
    `- Monte Carlo runs: ${output.nMcRuns.toLocaleString()} (seed=${output.seed})`,
    "",
    "## Verdict",
    `- Recommended material: **${winnerName}**`,
    `- Judge termination: ${output.stopReason}`,
    "",
    "## Ranked Shortlist",
    "",
    "| Rank | Material | Mass (kg) | Cost (INR) | beta | Pf (FORM) | Surv | Score | P(best) | Verdict |",
    "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
  ];
  output.evaluations.forEach((e, idx) => {
    const betaStr = Number.isFinite(e.reliability.beta) ? e.reliability.beta.toFixed(2) : "inf";
    lines.push(
      `| ${idx + 1} | ${e.material.name} | ${e.massKg.toFixed(2)} | ${Math.round(e.cost.totalCostInr).toLocaleString()} | ${betaStr} | ${e.reliability.pfAnalytical.toExponential(2)} | ${e.surv.toFixed(3)} | ${e.score.toFixed(3)} | ${(e.pBest * 100).toFixed(1)}% | ${e.verdict} |`,
    );
  });
  lines.push("", "## Adversarial Debate Summary", "");
  for (const m of output.transcript) {
    lines.push(`- **Round ${m.roundNum} — ${m.speaker} (${m.headline})**: ${m.message}`);
  }
  lines.push("", "## Why Not the Others", "");
  for (const item of output.whyNotOthers) {
    lines.push(`- **${item.material}** (${item.verdict}): ${item.reason}`);
  }
  lines.push(
    "",
    "---",
    "*Note: All material properties and cost parameters in this demo are PLACEHOLDER textbook values. Replace with cited handbook/supplier data before production use.*",
  );
  return lines.join("\n");
}

export function triggerFileDownload(
  content: string,
  filename: string,
  mimeType: string,
): void {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
