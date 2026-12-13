import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Pill, Risk, StatusPill } from "@/components/badges";
import { api, ApiError } from "@/lib/api";
import type { PullDetail } from "@/lib/types";

export const metadata: Metadata = { title: "Report" };

const card = "rounded border border-gray-200 bg-white p-4";

// The governance report (demo subset of M5, FR5.1-FR5.6).
export default async function ReportPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  let data: PullDetail;
  try {
    data = await api<PullDetail>(`/api/pulls/${encodeURIComponent(id)}`);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) notFound();
    throw e;
  }
  const { pull_request: pr, report } = data;
  return (
    <article className="max-w-5xl space-y-4">
      <Link href={`/pulls?repo=${data.repository.id}`} className="text-sm text-blue-700 hover:underline">← Pull requests</Link>
      <header className={card}>
        <h1 className="text-lg font-semibold"><span className="font-mono text-gray-500">#{pr.number}</span> {pr.title}</h1>
        <p className="mt-1 text-sm text-gray-600">
          {pr.author} · <span className="font-mono">{pr.head_ref} → {pr.base_ref}</span> · head <span className="font-mono">{pr.head_sha.slice(0, 7)}</span>
          {data.analyzed_at && <> · analyzed {new Date(data.analyzed_at).toLocaleString()}</>}
        </p>
        <p className="mt-2 flex items-center gap-2 text-sm">
          <StatusPill status={data.status} />
          {report?.quality_category && <>PR Quality Category <Pill value={report.quality_category} /></>}
        </p>
      </header>
      {data.status === "failed" && (
        <p role="alert" className="rounded border border-red-200 bg-red-50 p-4 text-sm text-red-900">
          Analysis failed: {data.failure_reason ?? "unknown error"}. Push a new commit to analyse again.
        </p>
      )}
      {data.status === "pending" && <p className={`${card} text-sm text-gray-600`}>Analysis is pending; this page shows the report once it finishes.</p>}
      {report?.risk && report.change_impact && (
        <>
          <div className="grid grid-cols-2 gap-4">
            <section className={card}>
              <h2 className="text-sm font-medium text-gray-500">Risk</h2>
              <p className="mt-1"><Risk probability={report.risk.probability} band={report.risk.band} /> <span className="text-xs text-gray-500">{report.risk.model_kind} model</span></p>
              {report.risk.retraining_needed && <p className="mt-1 text-xs text-amber-800">Retraining needed: the stored repository model cannot be used.</p>}
              <table className="mt-2 w-full text-sm"><tbody>
                {report.risk.contributions.map((c) => (
                  <tr key={c.feature}><td className="font-mono">{c.feature}</td><td className="font-mono">{Number.isInteger(c.value) ? c.value : c.value.toFixed(3)}</td><td className="text-right font-mono">{c.contribution >= 0 ? "+" : ""}{c.contribution.toFixed(2)}</td></tr>
                ))}
              </tbody></table>
              <p className="mt-1 text-xs text-gray-500">Contributions are on the log-odds scale.</p>
            </section>
            <section className={card}>
              <h2 className="text-sm font-medium text-gray-500">Change Impact Score</h2>
              <p className="mt-1 font-mono text-lg">{report.change_impact.score.toFixed(2)}</p>
              <p className="text-sm text-gray-600">{report.change_impact.direct} direct dependents, {report.change_impact.indirect} indirect, {report.change_impact.modules} modules affected</p>
              <h2 className="mt-4 text-sm font-medium text-gray-500">CDI delta</h2>
              {report.cdi ? (
                <>
                  <p className="font-mono text-lg">{report.cdi.value >= 0 ? "+" : ""}{report.cdi.value.toFixed(2)} <span className="font-sans text-xs text-gray-500">Limited Debt Mode{report.cdi.provisional ? ", provisional" : ""}</span></p>
                  <p className="font-mono text-xs text-gray-600">{Object.entries(report.cdi.components).map(([k, v]) => `${k} ${v >= 0 ? "+" : ""}${v}`).join(" · ")}</p>
                </>
              ) : <p className="text-sm text-gray-600">{report.cdi_unavailable ?? "Unavailable"}</p>}
            </section>
          </div>
          <section className={card}>
            <h2 className="text-sm font-medium text-gray-500">New violations ({report.violations.length})</h2>
            {report.violations.length === 0 ? <p className="mt-1 text-sm text-gray-600">This pull request introduces no violations.</p> : (
              <ul className="mt-2 divide-y divide-gray-100 text-sm">
                {report.violations.map((v, i) => (
                  <li key={i} className="py-2">
                    <p className="flex items-center gap-2"><Pill value={v.severity} /><span className="font-mono">{v.source}{v.line !== null ? `:${v.line}` : ""}</span><span className="font-mono text-gray-500">{v.rule_id}</span></p>
                    <p className="mt-1">{v.message}</p>
                    {v.suggested_fix && <p className="text-gray-600">Fix: {v.suggested_fix}</p>}
                  </li>
                ))}
              </ul>
            )}
          </section>
          {((report.config_issues?.length ?? 0) > 0 || report.policy_files_changed) && (
            <section className={card}>
              <h2 className="text-sm font-medium text-gray-500">Configuration</h2>
              {report.policy_files_changed && <p className="text-sm">This pull request changes policy files; the default branch&apos;s policies were applied.</p>}
              <ul className="mt-1 font-mono text-xs">{[...(report.config_issues ?? []), ...(report.changed_policy_issues ?? [])].map((i) => <li key={i}>{i}</li>)}</ul>
            </section>
          )}
          {(report.custom_rules?.length ?? 0) > 0 && (
            <section className={card}>
              <h2 className="text-sm font-medium text-gray-500">Custom rules</h2>
              <ul className="mt-1 text-sm">{report.custom_rules!.map((r) => <li key={r.path}><span className="font-mono">{r.rule_id ?? r.path}</span>: {r.status.replace("_", " ")}{r.error ? ` (${r.error})` : ""}</li>)}</ul>
            </section>
          )}
          <p className="text-xs text-gray-500">AI summary: not part of this release. MergeSentinel reports findings only; it does not block or approve merges.</p>
        </>
      )}
    </article>
  );
}
