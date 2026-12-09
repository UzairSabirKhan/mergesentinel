"""Mining pilot on encode/httpx (design §5.2; skills guide Module 3 step 1).

Measures what the decision log leaves "after the pilot": unit kinds, bug-fix volume, the SZZ
unmapped fraction, revert formats, introduce-to-fix delays, positives available under several
W, and stage timings. Run: .venv/bin/python -m evaluation.pilot [name ...]
(default httpx; the same measurement on the baseline repositories informs the W decision).
"""

import random
import sys
import subprocess
import time
from datetime import timedelta
from pathlib import Path

import pandas as pd

from evaluation.common import DATA, clone_for_training, is_row
from ms_core.adapters.git_cli import GitCliAdapter
from ms_core.domain.history.units import integration_units
from ms_core.domain.risk.labelling import ChangeLabeller

OUT_ROOT = Path(__file__).resolve().parent / "outputs" / "pilot"
REPOS = {
    "httpx": ("https://github.com/encode/httpx", "master"),
    "flask": ("https://github.com/pallets/flask", "main"),
    "requests": ("https://github.com/psf/requests", "main"),
    "express": ("https://github.com/expressjs/express", "master"),
    "axios": ("https://github.com/axios/axios", "v1.x"),
}
WINDOWS = (90, 180, 365)
NO_LIMIT = 36500


def split_counts(rows: pd.DataFrame, labels: dict, snapshot, w: int) -> dict:
    df = rows.copy()
    df["label"] = [labels[s].label for s in df["sha"]]
    labelled = df[df["merged_at"] <= snapshot - timedelta(days=w)].sort_values("merged_at")
    n = len(labelled)
    prod_val = labelled.iloc[int(n * 0.8):]
    prod_train = labelled.iloc[: int(n * 0.8)]
    t = labelled["merged_at"].iloc[int(n * 0.8)] if n else None
    pool = labelled[labelled["merged_at"] <= t - timedelta(days=w)] if n else labelled
    test = labelled[labelled["merged_at"] > t] if n else labelled
    k = int(len(pool) * 0.8)
    return {
        "W": w,
        "labelled_rows": n,
        "positives": int(labelled["label"].sum()),
        "prod_train_pos": int(prod_train["label"].sum()),
        "prod_val_pos": int(prod_val["label"].sum()),
        "eval_train_rows": k,
        "eval_train_pos": int(pool.iloc[:k]["label"].sum()),
        "eval_val_pos": int(pool.iloc[k:]["label"].sum()),
        "eval_test_rows": len(test),
        "eval_test_pos": int(test["label"].sum()),
        "rows_lost_to_gap": n - len(pool) - len(test),
    }


def main(name: str) -> None:
    url, branch = REPOS[name]
    out = OUT_ROOT if name == "httpx" else OUT_ROOT / name
    out.mkdir(parents=True, exist_ok=True)
    timings: dict[str, float] = {}
    t0 = time.perf_counter()
    repo = clone_for_training(url, DATA / f"{name}.git", branch)
    git = GitCliAdapter(repo)
    tip = git.resolve("HEAD")
    timings["clone"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    units = integration_units(git, tip)
    timings["units"] = time.perf_counter() - t0
    snapshot = units[-1].merged_at

    t0 = time.perf_counter()
    rows = pd.DataFrame(
        {"sha": u.sha, "merged_at": u.merged_at, "kind": u.kind, "row": is_row(git, u)}
        for u in units
    )
    timings["row_filter"] = time.perf_counter() - t0
    data_rows = rows[rows["row"]]

    labeller = ChangeLabeller()
    fixes = labeller.bug_fixes(units)
    sample = random.Random(42).sample(fixes, min(30, len(fixes)))
    pd.DataFrame(
        {"sha": f.sha[:12], "message_line": f.message_line, "is_real_fix (hand check)": ""}
        for f in sample
    ).to_csv(out / "fix_sample.csv", index=False)

    t0 = time.perf_counter()
    all_labels, stats = labeller.label(git, units, NO_LIMIT, lambda: False)
    timings["label_unlimited"] = time.perf_counter() - t0
    delays = pd.Series(stats.delays_days, dtype=float)
    delays.to_frame("delay_days").to_csv(out / "delays.csv", index=False)

    per_w = []
    for w in WINDOWS:
        t0 = time.perf_counter()
        labels, _ = labeller.label(git, units, w, lambda: False)
        timings[f"label_W{w}"] = time.perf_counter() - t0
        per_w.append(split_counts(data_rows, labels, snapshot, w))
    per_w_df = pd.DataFrame(per_w)
    per_w_df.to_csv(out / "positives_by_window.csv", index=False)

    wt = DATA / f"{name}-worktree"
    subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", "--detach", str(wt), tip],
                   check=True, capture_output=True)  # fmt: skip
    common = [
        subprocess.run(["git", "-C", str(p), "rev-parse", "--path-format=absolute",
                        "--git-common-dir"], capture_output=True, text=True).stdout.strip()
        for p in (repo, wt)
    ]  # fmt: skip
    subprocess.run(["git", "-C", str(repo), "worktree", "remove", "--force", str(wt)],
                   check=True, capture_output=True)  # fmt: skip

    kinds = rows["kind"].value_counts().to_dict()
    unmapped = stats.unmapped_lines / stats.blamed_lines if stats.blamed_lines else 0.0
    q = delays.quantile([0.5, 0.75, 0.9]) if len(delays) else pd.Series(dtype=float)
    lines = [
        f"# {name} mining pilot",
        "",
        f"Repository: {url} @ {tip} (snapshot {snapshot.isoformat()}), D-103 clone.",
        "",
        "## History",
        f"- First-parent units: {len(units)}; by kind: {kinds}",
        f"- Training rows (non-bot, touching supported files): {int(rows['row'].sum())}",
        f"- Single-parent share (squash + single): "
        f"{(kinds.get('squash', 0) + kinds.get('single', 0)) / len(units):.3f}",
        "",
        "## Labelling (no window limit)",
        f"- Bug-fix units: {stats.fixes} (hand-check sample: fix_sample.csv, 30 lines)",
        f"- Blamed lines: {stats.blamed_lines}; unmapped: {stats.unmapped_lines} "
        f"({unmapped:.3%})",
        f"- Reverts found: {stats.reverts}; formats: {stats.revert_formats}",
        f"- Introduce-to-fix delay (days), {len(delays)} pairs: "
        + (", ".join(f"p{int(k * 100)} {v:.1f}" for k, v in q.items()) if len(q) else "none"),
        f"- Share of pairs within 90 / 180 / 365 days: "
        + " / ".join(f"{(delays <= w).mean():.3f}" for w in WINDOWS),
        "",
        "## Positives by window (rows only; spec minimums 30 train / 10 validation)",
        "",
        per_w_df.to_markdown(index=False),
        "",
        "## V-19",
        f"- git-common-dir from the bare repository: {common[0]}",
        f"- git-common-dir from a worktree: {common[1]}",
        f"- Same: {common[0] == common[1]}",
        "",
        "## Timings (seconds)",
        "",
        pd.Series(timings).round(1).to_frame("seconds").to_markdown(),
    ]
    (out / "pilot.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    for repo_name in sys.argv[1:] or ["httpx"]:
        main(repo_name)
