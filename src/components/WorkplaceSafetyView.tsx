import { AlertTriangle, Loader2, Upload } from "lucide-react";
import { useState, type ChangeEvent } from "react";

interface SafetyResponse {
  verificationId: string;
  model: string;
  cached: boolean;
  latencyMs: number;
  keyEnvSource: string;
  usage: {
    inputTokens: number;
    outputTokens: number;
    totalTokens: number;
  };
  assessment: {
    identifiedHazards: Array<{
      hazard: string;
      category: string;
      riskSuggestion: "Low" | "Moderate" | "High" | "Critical";
      rationale: string;
    }>;
    exposureConcerns: string[];
    recommendedControlsForReview: string[];
    missingSafetyInformation: string[];
    inspectionRequirements: string[];
    humanVerificationChecklist: string[];
    imageObservations: string;
    certificationDisclaimer: string;
  };
}

interface WorkplaceSafetyViewProps {
  onVerificationUpdated?: () => void;
}

export function WorkplaceSafetyView({
  onVerificationUpdated,
}: WorkplaceSafetyViewProps) {
  const [workplaceDescription, setWorkplaceDescription] = useState(
    "EV battery enclosure joining cell handling aluminium and mild steel trays using structural adhesive, SPR tooling, and MIG repair station.",
  );
  const [machineryList, setMachineryList] = useState(
    "Two robotic SPR cells, overhead hoist, pneumatic adhesive dispenser, MIG welding booth, battery lift table.",
  );
  const [workerActivities, setWorkerActivities] = useState(
    "Loading raw trays, applying primer, manual touch-up welding, inspecting adhesive beads, forklift material transfer.",
  );
  const [factoryLayout, setFactoryLayout] = useState(
    "Compact U-shaped cell with shared pedestrian aisle next to forklift turn lane and flammable adhesive cabinet 4 m from weld bay.",
  );
  const [existingSafetyMeasures, setExistingSafetyMeasures] = useState(
    "Safety glasses, standard gloves, partial light curtains on Cell A, wall-mounted dry chemical extinguisher.",
  );
  const [environmentalConditions, setEnvironmentalConditions] = useState(
    "Ambient 32 C summer humidity, localized welding fume haze near bay 2.",
  );
  const [imagePayload, setImagePayload] = useState<{
    mimeType: string;
    base64Data: string;
    previewUrl: string;
    name: string;
  } | null>(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [result, setResult] = useState<SafetyResponse | null>(null);
  const [checkedItems, setCheckedItems] = useState<Record<number, boolean>>({});

  const handleImageChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
      setErrorMsg("Please upload a PNG, JPEG, or WebP image.");
      return;
    }
    if (file.size > 6 * 1024 * 1024) {
      setErrorMsg("Image must be 6 MB or smaller.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = String(reader.result || "");
      const base64 = dataUrl.includes(",") ? dataUrl.split(",")[1] : dataUrl;
      setImagePayload({
        mimeType: file.type,
        base64Data: base64,
        previewUrl: dataUrl,
        name: file.name,
      });
      setErrorMsg(null);
    };
    reader.readAsDataURL(file);
  };

  const handleAnalyze = async () => {
    setLoading(true);
    setErrorMsg(null);
    setCheckedItems({});
    try {
      const resp = await fetch("/api/safety/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          workplaceDescription,
          machineryList,
          workerActivities,
          factoryLayout,
          existingSafetyMeasures,
          environmentalConditions,
          image: imagePayload
            ? {
                mimeType: imagePayload.mimeType,
                base64Data: imagePayload.base64Data,
              }
            : undefined,
        }),
      });
      const json = await resp.json();
      if (!resp.ok) {
        throw new Error(json.error || `HTTP ${resp.status}`);
      }
      setResult(json as SafetyResponse);
      onVerificationUpdated?.();
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Safety analysis request failed.",
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="grid grid-cols-1 lg:grid-cols-[400px_1fr] gap-6 items-start">
      <div className="bg-white border border-slate-200 rounded-md p-5 flex flex-col gap-3">
        <div>
          <h1 className="text-base font-semibold text-slate-900">
            Workplace Safety Analysis
          </h1>
          <p className="text-xs text-slate-600 mt-0.5">
            Powered by Gemini Key 4. Pre-screening aid only — never certifies a workplace as safe.
          </p>
        </div>

        <label className="flex flex-col gap-1 text-xs font-medium text-slate-700">
          Workplace description
          <textarea
            rows={3}
            value={workplaceDescription}
            onChange={(e) => setWorkplaceDescription(e.target.value)}
            className="p-2.5 border border-slate-300 rounded text-xs text-slate-900"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs font-medium text-slate-700">
          Machinery list
          <textarea
            rows={2}
            value={machineryList}
            onChange={(e) => setMachineryList(e.target.value)}
            className="p-2.5 border border-slate-300 rounded text-xs text-slate-900"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs font-medium text-slate-700">
          Worker activities
          <textarea
            rows={2}
            value={workerActivities}
            onChange={(e) => setWorkerActivities(e.target.value)}
            className="p-2.5 border border-slate-300 rounded text-xs text-slate-900"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs font-medium text-slate-700">
          Factory layout
          <textarea
            rows={2}
            value={factoryLayout}
            onChange={(e) => setFactoryLayout(e.target.value)}
            className="p-2.5 border border-slate-300 rounded text-xs text-slate-900"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs font-medium text-slate-700">
          Existing safety measures
          <textarea
            rows={2}
            value={existingSafetyMeasures}
            onChange={(e) => setExistingSafetyMeasures(e.target.value)}
            className="p-2.5 border border-slate-300 rounded text-xs text-slate-900"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs font-medium text-slate-700">
          Environmental conditions
          <input
            type="text"
            value={environmentalConditions}
            onChange={(e) => setEnvironmentalConditions(e.target.value)}
            className="h-9 px-2.5 border border-slate-300 rounded text-xs text-slate-900"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs font-medium text-slate-700">
          Optional workplace photo (PNG/JPEG/WebP, max 6 MB)
          <span className="inline-flex items-center gap-2 h-9 px-3 border border-dashed border-slate-300 rounded bg-slate-50 text-xs text-slate-700 cursor-pointer hover:bg-slate-100">
            <Upload className="w-3.5 h-3.5" aria-hidden="true" />
            {imagePayload ? imagePayload.name : "Upload workplace photo"}
            <input
              type="file"
              accept="image/png,image/jpeg,image/webp"
              onChange={handleImageChange}
              className="sr-only"
            />
          </span>
        </label>

        {imagePayload && (
          <div className="flex items-center gap-3">
            <img
              src={imagePayload.previewUrl}
              alt="Uploaded workplace preview"
              className="w-16 h-16 object-cover rounded border border-slate-200"
            />
            <button
              type="button"
              onClick={() => setImagePayload(null)}
              className="text-xs text-rose-700 underline"
            >
              Remove image
            </button>
          </div>
        )}

        <button
          type="button"
          onClick={handleAnalyze}
          disabled={loading}
          className="mt-1 h-10 px-4 bg-blue-700 hover:bg-blue-800 disabled:bg-slate-400 text-white text-xs font-medium rounded inline-flex items-center justify-center gap-2"
        >
          {loading && <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />}
          {loading ? "Assessing hazards..." : "Run safety pre-screening"}
        </button>
      </div>

      <div className="bg-white border border-slate-200 rounded-md p-6 flex flex-col gap-5">
        {errorMsg && (
          <div
            role="alert"
            className="p-4 bg-rose-50 border border-rose-200 rounded text-xs text-rose-900 flex items-start gap-2.5"
          >
            <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
            <span>{errorMsg}</span>
          </div>
        )}

        {!result && !errorMsg && (
          <div className="p-6 bg-slate-50 border border-slate-200 rounded text-sm text-slate-600">
            Provide workplace context or a shop-floor photograph to generate potential hazard findings, recommended controls for EHS review, and a human verification checklist.
          </div>
        )}

        {result && (
          <>
            <div className="flex flex-wrap items-baseline justify-between gap-2 pb-4 border-b border-slate-200">
              <h2 className="text-lg font-semibold text-slate-900">
                Potential Hazard Assessment (For Professional EHS Review)
              </h2>
              <span className="text-xs font-mono text-slate-500">
                {result.model} · {result.cached ? "cached" : `${result.latencyMs} ms`} ·{" "}
                {result.usage.totalTokens} tokens · key {result.keyEnvSource}
              </span>
            </div>

            <div className="flex flex-col gap-2.5">
              {result.assessment.identifiedHazards.map((h, i) => (
                <div
                  key={i}
                  className="p-3.5 border border-slate-200 rounded bg-slate-50 text-xs flex flex-col gap-1"
                >
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="font-semibold text-slate-900">
                      {h.hazard} <span className="text-slate-400">·</span>{" "}
                      <span className="font-normal text-slate-600">{h.category}</span>
                    </span>
                    <span
                      className={`font-mono font-semibold ${
                        h.riskSuggestion === "Critical" || h.riskSuggestion === "High"
                          ? "text-rose-800"
                          : "text-amber-800"
                      }`}
                    >
                      {h.riskSuggestion}
                    </span>
                  </div>
                  <p className="text-slate-700">{h.rationale}</p>
                </div>
              ))}
            </div>

            {result.assessment.imageObservations && (
              <p className="text-xs text-slate-700">
                <strong className="text-slate-900">Photo observations: </strong>
                {result.assessment.imageObservations}
              </p>
            )}

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-3 border-t border-slate-200 text-xs">
              <div>
                <h3 className="font-semibold text-slate-900 mb-1.5">
                  Exposure Concerns
                </h3>
                <ul className="list-disc pl-4 space-y-1 text-slate-700">
                  {result.assessment.exposureConcerns.map((x, i) => (
                    <li key={i}>{x}</li>
                  ))}
                </ul>
              </div>
              <div>
                <h3 className="font-semibold text-slate-900 mb-1.5">
                  Recommended Controls
                </h3>
                <ul className="list-disc pl-4 space-y-1 text-slate-700">
                  {result.assessment.recommendedControlsForReview.map((x, i) => (
                    <li key={i}>{x}</li>
                  ))}
                </ul>
              </div>
              <div>
                <h3 className="font-semibold text-slate-900 mb-1.5">
                  Missing Safety Information
                </h3>
                <ul className="list-disc pl-4 space-y-1 text-slate-700">
                  {result.assessment.missingSafetyInformation.map((x, i) => (
                    <li key={i}>{x}</li>
                  ))}
                </ul>
              </div>
            </div>

            <div className="pt-3 border-t border-slate-200">
              <h3 className="text-sm font-semibold text-slate-900 mb-2">
                Human EHS Verification Checklist
              </h3>
              <ul className="flex flex-col gap-1.5">
                {result.assessment.humanVerificationChecklist.map((item, i) => (
                  <li key={i}>
                    <label className="flex items-start gap-2 text-xs text-slate-700 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={Boolean(checkedItems[i])}
                        onChange={(e) =>
                          setCheckedItems((prev) => ({
                            ...prev,
                            [i]: e.target.checked,
                          }))
                        }
                        className="mt-0.5 h-3.5 w-3.5 accent-emerald-700"
                      />
                      <span className={checkedItems[i] ? "line-through text-slate-400" : ""}>
                        {item}
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            </div>

            <p className="text-xs text-amber-950 bg-amber-50 border border-amber-200 rounded px-3 py-2">
              {result.assessment.certificationDisclaimer} (Logged for human review: {result.verificationId})
            </p>
          </>
        )}
      </div>
    </section>
  );
}
