"""``msentinel``: the offline MergeSentinel CLI (Module 9; D-131, D-184).

Exit codes: 0 success / no new violations, 1 new violations or an invalid policy file,
2 error. Results go to stdout; diagnostics go to stderr.
"""

import argparse
import sys
from pathlib import Path

from ms_core.domain.config import Config, load_config
from ms_core.usecases.validate_policy import CONFIG_FILE, ValidatePolicy

from ms_cli import __version__
from ms_cli.analyze_cmd import run_analyze
from ms_cli.repo import find_repo_root, read_text
from ms_cli.retrain_cmd import run_retrain

EXIT_OK, EXIT_FINDINGS, EXIT_ERROR = 0, 1, 2


def _error(message: str) -> int:
    print(f"msentinel: {message}", file=sys.stderr)
    return EXIT_ERROR


def _policy_check(args: argparse.Namespace) -> int:
    path = Path(args.file)
    try:
        draft = path.read_bytes().decode("utf-8")
    except OSError as exc:
        return _error(f"cannot read {args.file}: {exc.strerror or exc}")
    except UnicodeDecodeError:
        return _error(f"cannot read {args.file}: not valid UTF-8")

    root = find_repo_root(Path.cwd())
    config, draft_path, others = Config(), args.file, {}
    if root is not None:
        absolute = path.resolve()
        if absolute.is_relative_to(root.resolve()):
            draft_path = absolute.relative_to(root.resolve()).as_posix()
        config_text = read_text(root / CONFIG_FILE)
        if config_text is not None:
            config, _ = load_config(config_text, CONFIG_FILE)
        for listed in config.policies:
            text = read_text(root / listed) if listed != draft_path else None
            if text is not None:
                others[listed] = text

    issues = ValidatePolicy().execute(draft, draft_path, others, config)
    for issue in issues:
        print(issue.render())
    errors = sum(1 for issue in issues if not issue.code.startswith("W"))
    print("valid" if errors == 0 else f"{errors} error(s)")
    return EXIT_FINDINGS if errors else EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="msentinel",
        description="MergeSentinel: offline pull-request risk and architecture checks.",
    )
    parser.add_argument("--version", action="version", version=f"msentinel {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="<command>")

    analyze = commands.add_parser(
        "analyze",
        help="analyse the current branch against its merge base with the default branch",
        description="Exit 0 if no new violations, 1 if there are new violations, 2 on error.",
    )
    analyze.add_argument(
        "--base", help="branch to compare against (default: the branch origin/HEAD points to)"
    )
    analyze.add_argument(
        "--model-dir", type=Path, help="keep results and models here instead of .git/mergesentinel"
    )
    analyze.add_argument(
        "--run-custom-rules", action="store_true",
        help="run the Python custom rules listed in ms-config.yaml (they are your repository's "
        "code; they are checked with ast first, but they are not sandboxed)",
    )  # fmt: skip
    analyze.set_defaults(handler=run_analyze)

    retrain = commands.add_parser(
        "retrain",
        help="train a repository-specific risk model from the default branch's history",
        description="Exit 0 when the run succeeds (also when the baseline is kept), 2 on error.",
    )
    retrain.add_argument(
        "--base", help="branch to train on (default: the branch origin/HEAD points to)"
    )
    retrain.add_argument(
        "--model-dir", type=Path, help="keep results and models here instead of .git/mergesentinel"
    )
    retrain.set_defaults(handler=run_retrain)

    policy = commands.add_parser("policy", help="work with Architecture Policy Language files")
    policy_commands = policy.add_subparsers(dest="policy_command", required=True, metavar="<sub>")
    check = policy_commands.add_parser(
        "check",
        help="check an .apl file as part of the repository's policy set",
        description="Exit 0 if valid, 1 if the policy set has errors, 2 if the file is unreadable.",
    )
    check.add_argument("file", help="path to the .apl file")
    check.set_defaults(handler=_policy_check)
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="backslashreplace")  # paths that are not valid UTF-8
    args = build_parser().parse_args(argv)
    try:
        return int(args.handler(args))
    except KeyboardInterrupt:
        return _error("interrupted")
    except Exception as exc:  # any failure is exit 2, never 1 ("new violations"), D-184
        return _error(f"error: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    sys.exit(main())
