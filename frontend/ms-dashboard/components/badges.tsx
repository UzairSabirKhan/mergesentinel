import type { Band, Status } from "@/lib/types";

// UI-5: always a text label; colour is an additional cue only.
const tone: Record<string, string> = {
  low: "bg-green-50 text-green-800 ring-green-600/20",
  medium: "bg-amber-50 text-amber-800 ring-amber-600/20",
  high: "bg-red-50 text-red-800 ring-red-600/20",
  critical: "bg-red-100 text-red-900 ring-red-700/30",
  analyzed: "bg-green-50 text-green-800 ring-green-600/20",
  pending: "bg-gray-100 text-gray-700 ring-gray-500/20",
  failed: "bg-red-50 text-red-800 ring-red-600/20",
};

const label = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export function Pill({ value }: { value: string }) {
  return (
    <span className={`inline-flex items-center rounded px-1.5 py-0.5 text-xs font-medium ring-1 ring-inset ${tone[value] ?? tone.pending}`}>
      {label(value)}
    </span>
  );
}

export function Risk({ probability, band }: { probability: number | null; band: Band | null }) {
  if (probability === null || band === null) return <span className="text-gray-400">—</span>;
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="font-mono text-sm">{probability.toFixed(2)}</span>
      <Pill value={band} />
    </span>
  );
}

// PR Quality Category: High quality is good news, so it must not reuse the risk colours.
const qualityTone: Record<string, string> = { high: tone.low, medium: tone.medium, low: tone.high };

export function QualityPill({ value }: { value: string }) {
  return (
    <span className={`inline-flex items-center rounded px-1.5 py-0.5 text-xs font-medium ring-1 ring-inset ${qualityTone[value] ?? tone.pending}`}>
      {label(value)} quality
    </span>
  );
}

export function StatusPill({ status }: { status: Status }) {
  return <Pill value={status} />;
}
