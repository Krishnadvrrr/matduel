import { AlertTriangle, Loader2, Upload } from "lucide-react";
import { useState, type ChangeEvent } from "react";

interface DiagnosisResponse {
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
  diagnosis: {
    possibleFailureCauses: Array<{
      cause: string;
      likelihoodNote: string;
      supportingEvidence: string;
    }>;
    affectedSubsystem: string;
    potentialSeverity: "Low" | "Medium" | "High" | "Critical";
    missingInformation: string[];
    inspectionRequirements: string[];
    technicianVerificationRequirements: string[];
    imageObservations: string;
    unverifiedDisclaimer: string;
  };
}

interface MachineFaultViewProps {
  onVerificationUpdated?: () => void;
}

export function MachineFaultView({
  onVerificationUpdated,
}: MachineFaultViewProps) {
  const [machineType, setMachineType] = useState("6-axis Robotic Spot Welder");
  const [symptoms, setSymptoms] = useState(
    "Intermittent weld splash and inconsistent nugget diameter on Station 4 flange welds after 3 hours of continuous shift operation.",
  );
  const [errorCodes, setErrorCodes] = useState("WELD-E204, COOL-W112");
  const [maintenanceHistory, setMaintenanceHistory] = useState(
    "Electrode tip dress performed 140 cycles ago; cooling manifold filter replaced 3 weeks ago.",
  );
  const [equipmentManualNotes, setEquipmentManualNotes] = useState(
    "Nominal secondary coolant flow >= 6.0 L/min at <= 28 C; electrode force 3.2 kN +/- 5%.",
  );
  const [sensorReadings, setSensorReadings] = useState(
    "Coolant flow 4.3 L/min, transformer temp 71 C, secondary current ripple +9%.",
  );
  const [faultLogs, setFaultLogs] = useState(
    "09:14 COOL-W112 low flow warning; 09:38 WELD-E204 resistance spike detected.",
  );
  const [imagePayload, setImagePayload] = useState<{
    mimeType: string;
    base64Data: string;
    previewUrl: string;
    name: string;
  } | null>(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [result, setResult] = useState<DiagnosisResponse | null>(null);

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
    try {
      const resp = await fetch("/api/diagnostics/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          machineType,
          symptoms,
          errorCodes,
          maintenanceHistory,
          equipmentManualNotes,
          sensorReadings,
          faultLogs,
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
      setResult(json as DiagnosisResponse);
      onVerificationUpdated?.();
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Fault diagnosis request failed.",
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
            Machine Fault Analysis
          </h1>
          <p className="text-xs text-slate-600 mt-0.5">
            Powered by Gemini Key 3 with optional multimodal equipment photo inspection.
          </p>
        </div>

        <label className="flex flex-col gap-1 text-xs font-medium text-slate-700">
          Machine type
          <input
            type="text"
            value={machineType}
            onChange={(e) => setMachineType(e.target.value)}
            className="h-9 px-2.5 border border-slate-300 rounded text-xs text-slate-900"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs font-medium text-slate-700">
          Observed symptoms
          <textarea
            rows={3}
            value={symptoms}
            onChange={(e) => setSymptoms(e.target.value)}
            className="p-2.5 border border-slate-300 rounded text-xs text-slate-900"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs font-medium text-slate-700">
          Error codes
          <input
            type="text"
            value={errorCodes}
            onChange={(e) => setErrorCodes(e.target.value)}
            className="h-9 px-2.5 font-mono border border-slate-300 rounded text-xs text-slate-900"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs font-medium text-slate-700">
          Sensor readings
          <textarea
            rows={2}
            value={sensorReadings}
            onChange={(e) => setSensorReadings(e.target.value)}
            className="p-2.5 font-mono border border-slate-300 rounded text-xs text-slate-900"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs font-medium text-slate-700">
          Fault logs
          <textarea
            rows={2}
            value={faultLogs}
            onChange={(e) => setFaultLogs(e.target.value)}
            className="p-2.5 font-mono border border-slate-300 rounded text-xs text-slate-900"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs font-medium text-slate-700">
          Maintenance history
          <textarea
            rows={2}
            value={maintenanceHistory}
            onChange={(e) => setMaintenanceHistory(e.target.value)}
            className="p-2.5 border border-slate-300 rounded text-xs text-slate-900"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs font-medium text-slate-700">
          Equipment manual notes
          <textarea
            rows={2}
            value={equipmentManualNotes}
            onChange={(e) => setEquipmentManualNotes(e.target.value)}
            className="p-2.5 border border-slate-300 rounded text-xs text-slate-900"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs font-medium text-slate-700">
          Optional equipment image (PNG/JPEG/WebP, max 6 MB)
          <span className="inline-flex items-center gap-2 h-9 px-3 border border-dashed border-slate-300 rounded bg-slate-50 text-xs text-slate-700 cursor-pointer hover:bg-slate-100">
            <Upload className="w-3.5 h-3.5" aria-hidden="true" />
            {imagePayload ? imagePayload.name : "Upload photograph"}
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
              alt="Uploaded equipment preview"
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
          {loading ? "Consulting Gemini..." : "Analyze machine fault"}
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
            Submit symptoms, logs, sensor readings, or an optional equipment image to generate structured unverified diagnostic hypotheses requiring technician verification.
          </div>
        )}

        {result && (
          <>
            <div className="flex flex-wrap items-baseline justify-between gap-2 pb-4 border-b border-slate-200">
              <div>
                <h2 className="text-lg font-semibold text-slate-900">
                  Candidate Diagnostic Findings (Unverified)
                </h2>
                <p className="text-xs text-slate-600 mt-0.5">
                  Affected subsystem: <strong>{result.diagnosis.affectedSubsystem}</strong> · Severity:{" "}
                  <strong className="text-rose-800">
                    {result.diagnosis.potentialSeverity}
                  </strong>
                </p>
              </div>
              <span className="text-xs font-mono text-slate-500">
                {result.model} · {result.cached ? "cached" : `${result.latencyMs} ms`} ·{" "}
                {result.usage.totalTokens} tokens · key {result.keyEnvSource}
              </span>
            </div>

            <div className="flex flex-col gap-3">
              <h3 className="text-sm font-semibold text-slate-900">
                Possible Failure Causes
              </h3>
              {result.diagnosis.possibleFailureCauses.map((c, i) => (
                <div
                  key={i}
                  className="p-3.5 bg-slate-50 border border-slate-200 rounded text-xs flex flex-col gap-1"
                >
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="font-semibold text-slate-900">{c.cause}</span>
                    <span className="font-mono text-slate-500">{c.likelihoodNote}</span>
                  </div>
                  <p className="text-slate-700">{c.supportingEvidence}</p>
                </div>
              ))}
            </div>

            {result.diagnosis.imageObservations && (
              <div className="text-xs text-slate-700">
                <strong className="text-slate-900">Image observations: </strong>
                {result.diagnosis.imageObservations}
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-3 border-t border-slate-200 text-xs">
              <div>
                <h4 className="font-semibold text-slate-900 mb-1.5">
                  Missing Information
                </h4>
                <ul className="list-disc pl-4 space-y-1 text-slate-700">
                  {result.diagnosis.missingInformation.map((m, i) => (
                    <li key={i}>{m}</li>
                  ))}
                </ul>
              </div>
              <div>
                <h4 className="font-semibold text-slate-900 mb-1.5">
                  Inspection Requirements
                </h4>
                <ul className="list-disc pl-4 space-y-1 text-slate-700">
                  {result.diagnosis.inspectionRequirements.map((m, i) => (
                    <li key={i}>{m}</li>
                  ))}
                </ul>
              </div>
              <div>
                <h4 className="font-semibold text-slate-900 mb-1.5">
                  Technician Verification
                </h4>
                <ul className="list-disc pl-4 space-y-1 text-slate-700">
                  {result.diagnosis.technicianVerificationRequirements.map((m, i) => (
                    <li key={i}>{m}</li>
                  ))}
                </ul>
              </div>
            </div>

            <p className="text-xs text-amber-950 bg-amber-50 border border-amber-200 rounded px-3 py-2">
              {result.diagnosis.unverifiedDisclaimer} (Logged for human verification: {result.verificationId})
            </p>
          </>
        )}
      </div>
    </section>
  );
}
