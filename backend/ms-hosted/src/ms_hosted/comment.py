"""The governance comment (UI-8, Figure 2.8.1.1) and the stored report body (FR5.x).

Paths, rule names and messages come from the analysed pull request, so table cells are escaped
and wrapped in code spans: a '|' cannot break the table and an '@name' cannot notify anyone.
"""

import re

from ms_core.usecases.analyze_change import GovernanceReport

MAX_COMMENT = 65_536  # GitHub's comment body limit (D-174)
_SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
NOT_BLOCKING = "MergeSentinel reports findings only. It does not block or approve merges."
SUMMARY_OFF = "**Summary:** not available (the AI summary is not part of this release)"


def cell(text: str) -> str:
    """A code span: control characters (a lone CR ends a line in CommonMark) become '?'."""
    safe = re.sub(r"[\x00-\x1f\x7f]", "?", str(text))
    return "`" + safe.replace("`", "'").replace("|", "\\|") + "`"


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.3g}"


def violation_rows(violations: list, budget: int) -> list[str]:
    """The violations table, worst severity first, cut to ``budget`` characters with
    '…and N more' (D-174)."""
    ordered = sorted(violations, key=lambda v: _SEVERITY_ORDER.get(v.severity, 4))
    rows = ["| File | Rule | Severity |", "|---|---|---|"]
    used = sum(len(r) + 1 for r in rows) + 40  # room for the "and N more" line
    for shown, v in enumerate(ordered):
        where = f"{v.source}:{v.line}" if v.line is not None else v.source
        row = f"| {cell(where)} | {cell(v.rule_id)} | {v.severity.capitalize()} |"
        if used + len(row) + 1 > budget:
            return rows + [f"…and {len(ordered) - shown} more"]
        rows.append(row)
        used += len(row) + 1
    return rows


def render_comment(report: GovernanceReport, number: int, report_url: str) -> str:
    risk, impact = report.risk, report.change_impact
    factors = " · ".join(f"{n} = {_number(v)} ({c:+.2f})" for n, v, c in risk.contributions)
    lines = [f"## MergeSentinel report — PR #{number}", ""]
    lines.append(
        f"**Risk: {risk.probability:.2f} ({risk.band.capitalize()})** — calibrated probability, "
        f"{risk.model_kind} model"
    )
    lines += [f"Top factors: {factors}" if factors else "Top factors: none", ""]
    lines.append(
        f"**Change Impact Score: {impact.score:.2f}** — {impact.direct} direct dependents, "
        f"{impact.indirect} indirect, {impact.modules} modules affected"
    )
    lines += ["", f"**New violations ({len(report.new_violations)})**"]
    tail_index = len(lines)
    lines.append("")
    if report.cdi is not None:
        lines.append(f"**CDI delta: {report.cdi.value:+.2f}** (Limited Debt Mode, provisional)")
    else:
        lines.append(f"**CDI delta:** {report.cdi_unavailable or 'unavailable'}")
    lines.append(f"**PR Quality Category: {report.quality_category.capitalize()}**")
    if report.config_issues or report.changed_policy_issues:
        lines.append(f"**Configuration issues:** {len(report.config_issues)} (see the full report)")
    if report.policy_files_changed:
        lines.append("Policy files changed in this PR; the default branch's policies were applied.")
    lines += ["", SUMMARY_OFF, "", f"[Full report]({report_url})", "", NOT_BLOCKING]
    if report.new_violations:
        budget = MAX_COMMENT - len("\n".join(lines)) - 1
        lines[tail_index:tail_index] = violation_rows(report.new_violations, budget)
    return "\n".join(lines)


def render_failed(number: int, report_url: str) -> str:
    return "\n".join([
        f"## MergeSentinel report — PR #{number}", "",
        "**Analysis failed.** The error is recorded. Push a new commit to the pull request to "
        "analyse it again.", "", f"[Pull request status]({report_url})", "", NOT_BLOCKING,
    ])  # fmt: skip


def report_body(report: GovernanceReport) -> dict:
    """Everything the report page shows (FR5.1–FR5.6), as JSON-ready values."""
    risk, cdi = report.risk, report.cdi
    return {
        "base": report.base,
        "head": report.head,
        "risk": {
            "probability": risk.probability, "band": risk.band, "model_kind": risk.model_kind,
            "model_version": risk.model_version, "retraining_needed": risk.retraining_needed,
            "contributions": [
                {"feature": n, "value": v, "contribution": c} for n, v, c in risk.contributions
            ],
        },
        "change_impact": {
            "score": report.change_impact.score, "direct": report.change_impact.direct,
            "indirect": report.change_impact.indirect, "modules": report.change_impact.modules,
        },
        "violations": [
            {"rule_id": v.rule_id, "source": v.source, "target": v.target, "line": v.line,
             "severity": v.severity, "message": v.message, "suggested_fix": v.suggested_fix}
            for v in report.new_violations
        ],
        "cdi": None if cdi is None else {
            "value": cdi.value, "mode": cdi.mode, "provisional": cdi.provisional,
            "components": cdi.raw.as_dict(),
        },
        "cdi_unavailable": report.cdi_unavailable,
        "quality_category": report.quality_category,
        "config_issues": [i.render() for i in report.config_issues],
        "policy_files_changed": report.policy_files_changed,
        "changed_policy_issues": [i.render() for i in report.changed_policy_issues],
        "custom_rules": [
            {"path": o.path, "rule_id": o.rule_id, "status": o.result.status,
             "error": o.result.error}
            for o in report.custom_rule_results
        ],
        "skipped_files": list(report.skipped_files),
        "changed_files": [c.path for c in report.changed_files],
    }  # fmt: skip
