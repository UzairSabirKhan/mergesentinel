"use client";

import { useState, useTransition } from "react";
import { validateAction } from "@/lib/actions";
import type { ValidationResult } from "@/lib/types";

const KINDS = [["syntax", "Syntax errors"], ["semantic", "Semantic errors"], ["configuration", "Configuration errors"], ["warning", "Warnings"]] as const;

// M8 (FR8.1-FR8.6): editor with line numbers, errors by line, summary by type, Clear.
export function Validator({ repositoryId }: { repositoryId: string }) {
  const [path, setPath] = useState("policies/architecture.apl");
  const [text, setText] = useState("");
  const [result, setResult] = useState<ValidationResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const lines = text.split("\n");
  const flagged = new Set(result?.issues.filter((i) => i.file === path && i.kind !== "warning").map((i) => i.line));

  const validate = () =>
    start(async () => {
      setError(null);
      try {
        setResult(await validateAction(repositoryId, path, text));
      } catch (e) {
        setResult(null);
        setError(e instanceof Error ? e.message : "Validation failed");
      }
    });

  return (
    <div className="mt-4 space-y-3">
      <label className="flex items-center gap-2 text-sm">
        File path
        <input value={path} onChange={(e) => setPath(e.target.value)} className="w-80 rounded border border-gray-300 px-2 py-1 font-mono text-sm" />
      </label>
      <div className="flex overflow-hidden rounded border border-gray-300 bg-white font-mono text-sm">
        <ol aria-hidden className="select-none bg-gray-50 py-2 text-right text-gray-400">
          {lines.map((_, i) => (
            <li key={i} className={`px-2 leading-6 ${flagged.has(i + 1) ? "bg-red-100 font-semibold text-red-800" : ""}`}>{i + 1}</li>
          ))}
        </ol>
        <textarea
          aria-label="Policy text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          spellCheck={false}
          rows={Math.max(12, lines.length)}
          className="w-full resize-y p-2 leading-6 outline-none"
          placeholder={'layer api = "src/api/**"\nlayer data = "src/data/**"\ndeny api -> data severity high'}
        />
      </div>
      <div className="flex gap-2">
        <button onClick={validate} disabled={pending} className="rounded bg-blue-700 px-3 py-1.5 text-sm text-white disabled:opacity-60">
          {pending ? "Validating…" : "Validate"}
        </button>
        <button onClick={() => { setText(""); setResult(null); setError(null); }} className="rounded border border-gray-300 px-3 py-1.5 text-sm">Clear</button>
      </div>
      {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
      {result && (
        <div className="rounded border border-gray-200 bg-white p-4 text-sm">
          <p className={`font-medium ${result.passed ? "text-green-800" : "text-red-800"}`}>{result.passed ? "Validation passed" : "Validation failed"}</p>
          <p className="mt-1 text-gray-600">{KINDS.map(([k, label]) => `${label}: ${result.summary[k]}`).join(" · ")}</p>
          <ul className="mt-2 space-y-1">
            {result.issues.map((i, n) => (
              <li key={n} className="font-mono text-xs"><span className={i.kind === "warning" ? "text-amber-800" : "text-red-800"}>{i.code}</span> {i.file}:{i.line} {i.message}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
