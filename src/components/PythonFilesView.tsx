import { Check, Copy, Download } from "lucide-react";
import { useMemo, useState } from "react";
import { triggerFileDownload } from "../core/report";

const RAW_FILES = import.meta.glob(
  [
    "/app.py",
    "/config.py",
    "/eval.py",
    "/requirements.txt",
    "/README.md",
    "/core/*.py",
    "/backend/*.py",
    "/backend/requirements.txt",
    "/data/*",
    "/tests/*.py",
  ],
  { query: "?raw", import: "default", eager: true },
) as Record<string, string>;

export function PythonFilesView() {
  const filePaths = useMemo(
    () =>
      Object.keys(RAW_FILES)
        .map((p) => p.replace(/^\//, ""))
        .sort(),
    [],
  );
  const [selected, setSelected] = useState<string>(filePaths[0] ?? "app.py");
  const [copied, setCopied] = useState(false);

  const content = RAW_FILES[`/${selected}`] ?? "";

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  };

  const handleDownload = () => {
    const filename = selected.split("/").pop() ?? "file.txt";
    triggerFileDownload(content, filename, "text/plain;charset=utf-8");
  };

  return (
    <section className="bg-white border border-slate-200 rounded-md overflow-hidden">
      <div className="p-5 border-b border-slate-200 flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">
            Python 3.11 Source Files (Streamlit & FastAPI Backend)
          </h1>
          <p className="text-xs text-slate-600 mt-0.5">
            Streamlit: <code className="font-mono text-slate-900">streamlit run app.py</code> · FastAPI Gemini backend: <code className="font-mono text-slate-900">uvicorn backend.main:app --reload</code> · Tests: <code className="font-mono text-slate-900">python3 -m unittest tests/test_pipeline.py</code>
          </p>
        </div>
        <span className="text-xs font-mono text-slate-500">
          {filePaths.length} files
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[260px_1fr]">
        <nav
          aria-label="Project source files"
          className="border-b lg:border-b-0 lg:border-r border-slate-200 bg-slate-50 p-3 max-h-[300px] lg:max-h-[640px] overflow-y-auto"
        >
          <ul className="flex flex-col gap-0.5">
            {filePaths.map((path) => (
              <li key={path}>
                <button
                  type="button"
                  onClick={() => setSelected(path)}
                  className={`w-full text-left px-2.5 py-1.5 rounded text-xs font-mono transition-colors truncate ${
                    selected === path
                      ? "bg-blue-700 text-white font-medium"
                      : "text-slate-700 hover:bg-slate-200/70"
                  }`}
                >
                  {path}
                </button>
              </li>
            ))}
          </ul>
        </nav>

        <div className="flex flex-col min-w-0">
          <div className="px-4 py-2.5 border-b border-slate-200 bg-white flex items-center justify-between gap-3">
            <span className="text-xs font-mono font-semibold text-slate-900 truncate">
              {selected}
            </span>
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={handleCopy}
                className="inline-flex items-center gap-1.5 h-8 px-3 border border-slate-300 rounded text-xs font-medium text-slate-700 hover:bg-slate-50 whitespace-nowrap"
              >
                {copied ? (
                  <Check className="w-3.5 h-3.5 text-emerald-700" aria-hidden="true" />
                ) : (
                  <Copy className="w-3.5 h-3.5" aria-hidden="true" />
                )}
                {copied ? "Copied" : "Copy"}
              </button>
              <button
                type="button"
                onClick={handleDownload}
                className="inline-flex items-center gap-1.5 h-8 px-3 bg-slate-900 hover:bg-slate-800 rounded text-xs font-medium text-white whitespace-nowrap"
              >
                <Download className="w-3.5 h-3.5" aria-hidden="true" />
                Download
              </button>
            </div>
          </div>
          <pre className="p-4 text-[11.5px] leading-relaxed font-mono bg-slate-950 text-slate-100 overflow-x-auto max-h-[600px] overflow-y-auto">
            <code>{content}</code>
          </pre>
        </div>
      </div>
    </section>
  );
}
