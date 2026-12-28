import { PART_PRESETS, type PartSpec } from "../core/config";
import type { Material } from "../core/data";
import { normalizeWeights } from "../core/engine";

interface SpecSidebarProps {
  spec: PartSpec;
  materials: Material[];
  nMcRuns: number;
  seed: number;
  baselineOnly: boolean;
  onSelectPreset: (partType: string) => void;
  onChangeSpec: (patch: Partial<PartSpec>) => void;
  onChangeMcRuns: (val: number) => void;
  onChangeSeed: (val: number) => void;
  onToggleBaseline: (val: boolean) => void;
  onRun: () => void;
}

export function SpecSidebar({
  spec,
  materials,
  nMcRuns,
  seed,
  baselineOnly,
  onSelectPreset,
  onChangeSpec,
  onChangeMcRuns,
  onChangeSeed,
  onToggleBaseline,
  onRun,
}: SpecSidebarProps) {
  const [wW, wC, wR] = normalizeWeights(spec.wWeight, spec.wCost, spec.wRepair);

  return (
    <aside
      aria-label="Part specification controls"
      className="w-full lg:w-[292px] lg:shrink-0 bg-white border border-slate-200 rounded-md p-4 flex flex-col gap-3.5 lg:sticky lg:top-4 lg:self-start"
    >
      <div>
        <h2 className="text-sm font-semibold text-slate-900 mb-2">
          Part Specification
        </h2>
        <div className="flex flex-col gap-2">
          <label className="flex flex-col gap-0.5 text-[11px] font-medium text-slate-700">
            Part type
            <select
              value={spec.partType}
              onChange={(e) => onSelectPreset(e.target.value)}
              className="h-8 px-2 bg-white border border-slate-300 rounded text-xs text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
            >
              {Object.keys(PART_PRESETS).map((k) => (
                <option key={k} value={k}>
                  {k.charAt(0).toUpperCase() + k.slice(1)}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-0.5 text-[11px] font-medium text-slate-700">
            Joined-to material
            <select
              value={spec.joinedTo}
              onChange={(e) => onChangeSpec({ joinedTo: e.target.value })}
              className="h-8 px-2 bg-white border border-slate-300 rounded text-xs text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
            >
              {materials.map((m) => (
                <option key={m.name} value={m.name}>
                  {m.name}
                </option>
              ))}
            </select>
          </label>

          <div className="grid grid-cols-2 gap-2">
            <label className="flex flex-col gap-0.5 text-[11px] font-medium text-slate-700">
              Width b (m)
              <input
                type="number"
                step="0.05"
                min="0.05"
                max="5"
                value={spec.bM}
                onChange={(e) =>
                  onChangeSpec({ bM: Math.max(0.05, Number(e.target.value) || 0.05) })
                }
                className="h-8 px-2 font-mono tabular-nums bg-white border border-slate-300 rounded text-xs text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
              />
            </label>
            <label className="flex flex-col gap-0.5 text-[11px] font-medium text-slate-700">
              Length L (m)
              <input
                type="number"
                step="0.05"
                min="0.05"
                max="5"
                value={spec.lM}
                onChange={(e) =>
                  onChangeSpec({ lM: Math.max(0.05, Number(e.target.value) || 0.05) })
                }
                className="h-8 px-2 font-mono tabular-nums bg-white border border-slate-300 rounded text-xs text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
              />
            </label>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <label className="flex flex-col gap-0.5 text-[11px] font-medium text-slate-700">
              Stiffness S (N/m)
              <input
                type="number"
                step="500"
                min="100"
                max="500000"
                value={spec.stiffnessNM}
                onChange={(e) =>
                  onChangeSpec({
                    stiffnessNM: Math.max(100, Number(e.target.value) || 100),
                  })
                }
                className="h-8 px-2 font-mono tabular-nums bg-white border border-slate-300 rounded text-xs text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
              />
            </label>
            <label className="flex flex-col gap-0.5 text-[11px] font-medium text-slate-700">
              Load F (N)
              <input
                type="number"
                step="50"
                min="0"
                max="50000"
                value={spec.loadFN}
                onChange={(e) =>
                  onChangeSpec({ loadFN: Math.max(0, Number(e.target.value) || 0) })
                }
                className="h-8 px-2 font-mono tabular-nums bg-white border border-slate-300 rounded text-xs text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
              />
            </label>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <label className="flex flex-col gap-0.5 text-[11px] font-medium text-slate-700">
              Max mass (kg)
              <input
                type="number"
                step="1"
                min="0.5"
                max="500"
                value={spec.maxMassKg}
                onChange={(e) =>
                  onChangeSpec({
                    maxMassKg: Math.max(0.5, Number(e.target.value) || 0.5),
                  })
                }
                className="h-8 px-2 font-mono tabular-nums bg-white border border-slate-300 rounded text-xs text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
              />
            </label>
            <label className="flex flex-col gap-0.5 text-[11px] font-medium text-slate-700">
              Max cost (INR)
              <input
                type="number"
                step="500"
                min="500"
                max="500000"
                value={spec.maxCostInr}
                onChange={(e) =>
                  onChangeSpec({
                    maxCostInr: Math.max(500, Number(e.target.value) || 500),
                  })
                }
                className="h-8 px-2 font-mono tabular-nums bg-white border border-slate-300 rounded text-xs text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
              />
            </label>
          </div>

          <label className="flex flex-col gap-0.5 text-[11px] font-medium text-slate-700">
            Annual volume (parts/yr)
            <input
              type="number"
              step="5000"
              min="100"
              max="1000000"
              value={spec.annualVolume}
              onChange={(e) =>
                onChangeSpec({
                  annualVolume: Math.max(100, Number(e.target.value) || 100),
                })
              }
              className="h-8 px-2 font-mono tabular-nums bg-white border border-slate-300 rounded text-xs text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
            />
          </label>
        </div>
      </div>

      <div className="border-t border-slate-200 pt-3">
        <div className="flex items-baseline justify-between mb-2">
          <h3 className="text-xs font-semibold text-slate-900">
            Priority Weights
          </h3>
          <span className="text-[11px] font-mono tabular-nums text-slate-500">
            sum = 1.00
          </span>
        </div>
        <div className="flex flex-col gap-2">
          <label className="flex flex-col gap-1 text-[11px] text-slate-700">
            <div className="flex justify-between">
              <span className="font-medium">Weight</span>
              <span className="font-mono tabular-nums text-slate-900">
                {wW.toFixed(2)}
              </span>
            </div>
            <input
              type="range"
              min="0"
              max="1"
              step="0.05"
              value={spec.wWeight}
              onChange={(e) => onChangeSpec({ wWeight: Number(e.target.value) })}
              className="matduel-slider w-full"
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] text-slate-700">
            <div className="flex justify-between">
              <span className="font-medium">Cost</span>
              <span className="font-mono tabular-nums text-slate-900">
                {wC.toFixed(2)}
              </span>
            </div>
            <input
              type="range"
              min="0"
              max="1"
              step="0.05"
              value={spec.wCost}
              onChange={(e) => onChangeSpec({ wCost: Number(e.target.value) })}
              className="matduel-slider w-full"
            />
          </label>
          <label className="flex flex-col gap-1 text-[11px] text-slate-700">
            <div className="flex justify-between">
              <span className="font-medium">Joining / repair</span>
              <span className="font-mono tabular-nums text-slate-900">
                {wR.toFixed(2)}
              </span>
            </div>
            <input
              type="range"
              min="0"
              max="1"
              step="0.05"
              value={spec.wRepair}
              onChange={(e) => onChangeSpec({ wRepair: Number(e.target.value) })}
              className="matduel-slider w-full"
            />
          </label>
        </div>
      </div>

      <div className="border-t border-slate-200 pt-3 flex flex-col gap-2.5">
        <div className="grid grid-cols-2 gap-2">
          <label className="flex flex-col gap-0.5 text-[11px] font-medium text-slate-700">
            MC runs
            <input
              type="number"
              step="1000"
              min="500"
              max="50000"
              value={nMcRuns}
              onChange={(e) =>
                onChangeMcRuns(Math.min(50000, Math.max(500, Number(e.target.value) || 500)))
              }
              className="h-8 px-2 font-mono tabular-nums bg-white border border-slate-300 rounded text-xs text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
            />
          </label>
          <label className="flex flex-col gap-0.5 text-[11px] font-medium text-slate-700">
            Random seed
            <input
              type="number"
              step="1"
              min="0"
              max="999999"
              value={seed}
              onChange={(e) =>
                onChangeSeed(Math.max(0, Math.floor(Number(e.target.value) || 0)))
              }
              className="h-8 px-2 font-mono tabular-nums bg-white border border-slate-300 rounded text-xs text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
            />
          </label>
        </div>

        <label className="flex items-start gap-2 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={baselineOnly}
            onChange={(e) => onToggleBaseline(e.target.checked)}
            className="mt-0.5 h-3.5 w-3.5 accent-blue-700 rounded border-slate-300"
          />
          <span className="text-[11px] text-slate-700 leading-snug">
            Single-agent baseline (no critic loop)
          </span>
        </label>

        <button
          type="button"
          onClick={onRun}
          className="w-full h-9 px-3 bg-blue-700 hover:bg-blue-800 text-white text-xs font-medium rounded transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 focus-visible:ring-offset-2 whitespace-nowrap"
        >
          Re-run simulation
        </button>
      </div>
    </aside>
  );
}
