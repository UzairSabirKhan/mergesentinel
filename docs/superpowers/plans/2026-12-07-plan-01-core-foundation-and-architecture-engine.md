# Plan 01 — Core foundation, APL and the architecture engine

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A pip-installable `ms-core` with a read-only git adapter, the APL language, the dependency graph, policy evaluation (only-new violations), the Change Impact Score, and an `msentinel` CLI whose `policy check` and architecture-only `analyze` work offline.

**Architecture:** Hexagonal core (Spec 01 §3). Domain code is pure functions over in-memory values; git access only through `GitRepositoryPort`. The CLI is a thin argparse adapter.

**Tech Stack:** Python 3.14, tree-sitter 0.27.0 with python 0.25.0 / javascript 0.25.0 / typescript 0.23.2 grammars, pyyaml 6.0.4, pytest, git 2.43+.

**Spec:** `docs/specs/01-core-and-cli.md` (§2, §3, §4, §5, §6, §11). Later plans: 02 CDI, risk scoring, reviewers, quality, custom rules, SQLite, full `analyze`; 03 training and `retrain`; 04 hosted; 05 dashboard.

## Global Constraints

- Python `>=3.14,<3.15`; every runtime dependency pinned with `==`.
- `ms_core` imports none of: `socket`, `ssl`, `http`, `urllib`, `requests`, `httpx`, `aiohttp`, `ftplib`, `smtplib`, `xmlrpc`, `asyncio` streams. Enforced by `tests/test_no_network_imports.py`.
- Supported extensions exactly `.py .js .jsx .ts .tsx`; grammar mapping py→python, js/jsx→javascript, ts→typescript, tsx→tsx (D-165).
- Exit codes 0 / 1 / 2 as in Spec 01 §2.
- Severity vocabulary exactly `low`, `medium`, `high`, `critical`.
- Git is invoked only as `git -C <repo> <read-only subcommand>`; allowed subcommands: `rev-parse`, `merge-base`, `ls-tree`, `show`, `cat-file`, `diff`, `log`, `status`, `symbolic-ref`, `blame`, `rev-list`.

## Review Focus

1. A file under a policy glob that is not valid UTF-8 → skipped with a config-free warning, never a crash. Pinned in Task 6.
2. A Python file with a syntax error → its imports that Tree-sitter can still read are kept, and the analysis continues. Pinned in Task 6.
3. A repository whose `origin/HEAD` is unset → `analyze` exits 2 with "default branch unknown; pass --base". Pinned in Task 11.
4. An `.apl` file with Windows line endings or a trailing line without a newline → parses the same as LF. Pinned in Task 3.
5. Import cycles in the graph (including self-imports) → BFS and cycle detection terminate. Pinned in Task 8.

---

### Task 1: Monorepo scaffold, ms-core package, network guard

**Files:**
- Create: `backend/ms-core/pyproject.toml`, `backend/ms-core/src/ms_core/__init__.py`, `backend/ms-core/tests/test_no_network_imports.py`, `backend/ms-cli/pyproject.toml`, `backend/ms-cli/src/ms_cli/__init__.py`, `.gitignore`, `README.md`, `Makefile`

**Interfaces:**
- Produces: package `ms_core` (version `0.1.0`), package `ms_cli` with console script `msentinel = ms_cli.main:main`; `make test` runs pytest for both packages.

- [ ] **Step 1: Write the failing test** — `test_core_imports_no_network_modules()`: walk every `.py` under `src/ms_core`, parse with `ast`, collect `import x` / `from x import` top-level names, assert the intersection with the banned set in Global Constraints is empty; also assert `importlib.import_module("ms_core")` succeeds.
- [ ] **Step 2: Run** `cd backend/ms-core && pytest -q` → FAIL (package missing).
- [ ] **Step 3: Create** both `pyproject.toml` files (hatchling build backend, `requires-python = ">=3.14,<3.15"`, pinned deps for ms-core: tree-sitter==0.27.0, tree-sitter-python==0.25.0, tree-sitter-javascript==0.25.0, tree-sitter-typescript==0.23.2, pyyaml==6.0.4; ms-cli depends on `ms-core==0.1.0`), empty `__init__.py`s, Makefile target `test`.
- [ ] **Step 4: Run** `uv venv -p 3.14 .venv && uv pip install -e backend/ms-core -e backend/ms-cli pytest && make test` → PASS.
- [ ] **Step 5: Commit** `chore: scaffold monorepo, ms-core and ms-cli packages with network-import guard`

### Task 2: GitRepositoryPort and the git CLI adapter

**Files:**
- Create: `ms_core/ports/git.py`, `ms_core/adapters/git_cli.py`, `tests/conftest.py` (fixture `git_repo(tmp_path)` that builds a repo with helper `commit(files: dict[str,str], msg, author="a <a@x>") -> sha`), `tests/adapters/test_git_cli.py`

**Interfaces:**
- Produces (`ports/git.py`, a `typing.Protocol` named `GitRepositoryPort`):
  - `default_branch() -> str` (from `refs/remotes/origin/HEAD`; raises `DefaultBranchUnknown`)
  - `merge_base(a: str, b: str) -> str`
  - `resolve(rev: str) -> str` (full SHA)
  - `list_files(rev: str) -> list[str]` (repo-relative, `/` separators)
  - `read_file(rev: str, path: str) -> bytes`
  - `changed_files(base: str, head: str) -> list[ChangedFile]` where `ChangedFile(path: str, old_path: str | None, added: int, deleted: int, status: str)`
  - `is_shallow() -> bool`; `has_uncommitted_changes() -> bool`
  - `first_parent_commits(since: str | None, until: str) -> list[CommitInfo]` where `CommitInfo(sha, parents: tuple[str,...], author_name, author_email, authored_at: datetime, message)`
- `GitCliAdapter(repo_path: Path)` implements it with `subprocess.run(["git","-C",...], check=True, capture_output=True)`; uses `-c core.quotepath=off`; numstat `-` for binary counts as 0.

- [ ] **Step 1: Write failing tests:** `test_list_and_read_file` (commit `{"a/b.py":"x=1\n"}` → `list_files(sha)==["a/b.py"]`, `read_file(sha,"a/b.py")==b"x=1\n"`); `test_changed_files_numstat` (second commit edits one line, adds a file → statuses `M`,`A`, counts 1/1 and 2/0); `test_merge_base`; `test_is_shallow_false_then_true` (clone with `--depth 1` → True); `test_default_branch_unknown_raises`; `test_first_parent_commits_order` (oldest first, skips second-parent commits of a merge).
- [ ] **Step 2: Run** `pytest tests/adapters/test_git_cli.py -q` → FAIL.
- [ ] **Step 3: Implement** the protocol, dataclasses (frozen) and adapter.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(core): read-only git port and CLI adapter`

### Task 3: APL lexer and parser (E001)

**Files:**
- Create: `ms_core/domain/policy/ast.py`, `ms_core/domain/policy/parser.py`, `ms_core/domain/policy/errors.py`, `tests/domain/policy/test_parser.py`

**Interfaces:**
- Produces:
  - `PolicyIssue(code: str, line: int, message: str, file: str)` (frozen dataclass) in `errors.py`
  - AST (frozen dataclasses): `LayerDecl(name, patterns: tuple[str,...], line)`, `AllowRule(source, target, line)`, `DenyRule(source, target: str, target_is_package: bool, transitive: bool, severity: str | None, line)`, `PolicyFile(path, statements: tuple, issues: tuple[PolicyIssue,...])`
  - `parse_apl(text: str, path: str) -> PolicyFile` — never raises on bad input; each bad line yields one E001 and parsing continues with the next line.

- [ ] **Step 1: Write failing tests:** `test_parses_mockup_m8_valid_lines` (lines 3–11 of the M8 mockup → 4 LayerDecl, 2 AllowRule, 1 DenyRule with severity `critical`); `test_invalid_severity_is_E001` (`deny edge -> package "pg" severity urgent` → issue E001 line 1 message `invalid severity 'urgent' — expected low, medium, high or critical`); `test_transitive_allow_is_E001`; `test_multi_pattern_layer` (`layer core = "a/**", "b/**"`); `test_comments_blank_lines_crlf_and_no_final_newline` (same AST for LF and CRLF, last line without `\n`); `test_unterminated_string_E001`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** a hand-written tokenizer per line (tokens: NAME, STRING, ARROW `->`, TARROW `->>`, EQUALS, COMMA, keywords) and a recursive-descent statement parser (D-093) following Spec 01 §5.1.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(policy): APL tokenizer and recursive-descent parser`

### Task 4: Policy set and semantic checks (E002–E004)

**Files:**
- Create: `ms_core/domain/policy/policy_set.py`, `tests/domain/policy/test_semantics.py`

**Interfaces:**
- Consumes: `parse_apl`, AST from Task 3.
- Produces: `PolicySet(layers: dict[str, LayerDecl], allows: frozenset[tuple[str,str]], denies: tuple[DenyRule,...], issues: tuple[PolicyIssue,...], layer_order: tuple[str,...])` and `build_policy_set(files: list[PolicyFile], default_deny_severity: str) -> PolicySet`. Deny rules without severity get the default. A `PolicySet` with any issue is still returned; evaluation uses only error-free statements.

- [ ] **Step 1: Write failing tests:** `test_conflict_E002_points_to_other_line` (M8 lines 11 and 12 → E002 at line 12, message contains `(see line 11)`); `test_undeclared_layer_E003` (M8 line 13 → `undeclared layer 'cache'`); `test_duplicate_layer_across_files_E004` (two files → message names the other file and line); `test_default_severity_applied`; `test_closed_layers` (`closed_layers()` returns layers with any allow).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** → PASS; also run the full M8 text through parse + build and assert exactly the three issues E001@14, E002@12, E003@13 (Spec 01 acceptance test 1).
- [ ] **Step 5: Commit** `feat(policy): policy set with E002–E004 semantic checks`

### Task 5: ms-config.yaml loader

**Files:**
- Create: `ms_core/domain/config.py`, `tests/domain/test_config.py`

**Interfaces:**
- Produces: `Config` (frozen dataclass with the keys and defaults of Spec 01 §4: `policies: tuple[str,...]`, `default_deny_severity`, `closed_layer_severity`, `max_fan_in`, `max_fan_out`, `custom_rule_timeout_seconds`, `custom_rules`, `risk_bands: tuple[float,float,float]`, `summaries_enabled`, `teams: dict[str, tuple[str,...]]`) and `load_config(text: str | None, path: str = "ms-config.yaml") -> tuple[Config, list[PolicyIssue]]`. `None` text → defaults, no issues. Issues use codes `C001` (YAML syntax, with line) and `C002` (unknown key or wrong type, with line from the YAML node's `start_mark`).

- [ ] **Step 1: Write failing tests:** `test_missing_file_gives_defaults` (risk bands `(0.30,0.60,0.85)`, summaries False, timeout 10); `test_mockup_m3_config_parses` (the M3 text with `critical: 0.85`); `test_yaml_syntax_error_C001_has_line`; `test_unknown_key_C002_ignored`; `test_invalid_severity_value_C002`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** with `yaml.compose` to keep line marks. **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(core): ms-config.yaml loader with line-numbered errors`

### Task 6: Import extraction with Tree-sitter

**Files:**
- Create: `ms_core/domain/architecture/imports.py`, `tests/domain/architecture/test_imports.py`

**Interfaces:**
- Produces: `ImportRef(spec: str, line: int, kind: str, names: tuple[str, ...] = ())` where kind ∈ {`py_abs`, `py_rel`, `js`}; for `py_rel`, `spec` keeps the leading dots (e.g. `..pkg.mod`); `names` holds the imported names of `from x import a, b` so the resolver can try `x/a.py` before `x`; `extract_imports(path: str, source: bytes) -> list[ImportRef]`; `language_for(path) -> str | None`.

- [ ] **Step 1: Write failing tests:** Python `import a.b` → `ImportRef("a.b", 1, "py_abs")`; `from a import b` → `ImportRef("a", 1, "py_abs", ("b",))`; relative `from ..x import y` → `ImportRef("..x", 1, "py_rel", ("y",))`; JS `import x from './a'`, `export * from "../b"`, `require('c')`, `import('d')`; TSX file with JSX parses; a Python file with a syntax error still yields its valid import; non-UTF-8 bytes yield `[]` and no exception.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** with Tree-sitter queries per language; cache `Parser` per language. **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(architecture): Tree-sitter import extraction for py/js/jsx/ts/tsx`

### Task 7: Import resolution and the dependency graph

**Files:**
- Create: `ms_core/domain/architecture/graph.py`, `ms_core/domain/architecture/resolve.py`, `tests/domain/architecture/test_graph.py`

**Interfaces:**
- Consumes: `extract_imports`, `GitRepositoryPort.list_files/read_file`.
- Produces: `DependencyGraph` with `files: frozenset[str]`, `edges: frozenset[tuple[str,str]]` (target may be `package:<name>`), `fan_in(f) -> int`, `fan_out(f) -> int` (file targets only), `dependents(f) -> set[str]`; `build_graph(git: GitRepositoryPort, rev: str) -> DependencyGraph`; `resolve_import(importer: str, ref: ImportRef, files: frozenset[str]) -> str` returning a file path or `package:<name>` per Spec 01 §6.

- [ ] **Step 1: Write failing tests:** Python absolute from root and from `src/`; relative `..`; `x.py` preferred over `x/__init__.py`; JS `./a` → `a.ts`, `./dir` → `dir/index.tsx`; bare `@s/p/x` → `package:@s/p`; graph from a fixture repo commit equals the expected edge set.
- [ ] **Step 2–4:** run FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(architecture): import resolution and file dependency graph`

### Task 8: Policy evaluation — deny, closed layers, transitive deny, built-ins, only-new

**Files:**
- Create: `ms_core/domain/policy/layers.py`, `ms_core/domain/policy/evaluator.py`, `ms_core/domain/architecture/builtins.py`, `tests/domain/policy/test_evaluator.py`

**Interfaces:**
- Consumes: `PolicySet`, `DependencyGraph`, `Config`.
- Produces: `Violation(rule_id: str, source: str, target: str, severity: str, line: int | None, message: str, suggested_fix: str)` with `identity() -> tuple`; `assign_layers(files, policy_set) -> dict[str, str]` (first match, Spec 01 §5.2, globs via a `**`-aware matcher in `layers.py`); `PolicyEvaluator.violations(policy_set, graph, config) -> set[Violation]`; `PolicyEvaluator.new_violations(policy_set, base: DependencyGraph, head: DependencyGraph, config) -> list[Violation]` sorted by (severity desc, source, target). Rule ids: `deny:<src>-><dst>`, `deny:<src>->>`, `package:<src>-><pkg>`, `closed:<layer>`, `builtin:cycle`, `builtin:coupling`.

- [ ] **Step 1: Write failing tests:** Spec 01 acceptance tests 2 and 3 as unit tests on hand-built graphs; same-layer edge never violates; unlayered file ignored; deny beats allow; package deny; `builtin:cycle` only when the component cycle is new; `builtin:coupling` only when the threshold is newly crossed; a graph with a self-import and a 3-file cycle terminates.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(policy): evaluator with only-new violations, transitive deny and built-in rules`

### Task 9: Change Impact Score

**Files:**
- Create: `ms_core/domain/architecture/impact.py`, `tests/domain/architecture/test_impact.py`

**Interfaces:**
- Produces: `ChangeImpact(score: float, direct: int, indirect: int, modules: int)`; `change_impact(graph: DependencyGraph, changed: set[str]) -> ChangeImpact` per Spec 01 §6.

- [ ] **Step 1: Write failing tests:** chain `a→b→c`, change `c` → direct 1 (`b`), indirect 1 (`a`), score `2/2 = 1.0`; isolated change → 0.0; all files changed → 0.0 (denominator 0); cycle terminates.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat(architecture): Change Impact Score`

### Task 10: ValidatePolicy use case and `msentinel policy check`

**Files:**
- Create: `ms_core/usecases/validate_policy.py`, `ms_cli/main.py`, `tests/usecases/test_validate_policy.py`, `backend/ms-cli/tests/test_policy_check.py`

**Interfaces:**
- Produces: `ValidatePolicy.execute(draft_text: str, draft_path: str, other_files: dict[str,str], config: Config) -> list[PolicyIssue]` (D-246: the draft replaces the file of the same path in the set); CLI `main(argv: list[str] | None = None) -> int`.
- CLI output format per issue: `<file>:<line>: <code> <message>`; final line `valid` or `N error(s)`.

- [ ] **Step 1: Write failing tests:** use case on the M8 text → three issues; CLI on a valid file → exit 0 and `valid`; on M8 → exit 1; missing file → exit 2 with `cannot read`; inside a fixture repo whose `ms-config.yaml` lists another file declaring `api` → E004 reported.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat(cli): msentinel policy check`

### Task 11: `msentinel analyze` (architecture part)

**Files:**
- Create: `ms_core/usecases/analyze_change.py` (architecture subset: `AnalyzeChange.execute(default_branch: str, head: str, context: AnalysisContext) -> ArchitectureResult`), `ms_cli/analyze_cmd.py`, `backend/ms-cli/tests/test_analyze_cmd.py`

**Interfaces:**
- Consumes: Tasks 2, 5, 7, 8, 9.
- Produces: `ArchitectureResult(base: str, head: str, new_violations: list[Violation], change_impact: ChangeImpact, config_issues: list[PolicyIssue], policy_files_changed: bool, changed_files: list[ChangedFile])`. Config and policies are read at the merge base (FR12.15); changed config/policy files are validated at head and reported, not applied (FR12.16). Plan 02 extends this result; keep the class name.
- CLI behaviour per Spec 01 §11 for: `--base`, `origin/HEAD` lookup, shallow refusal (exit 2), uncommitted warning on stderr, "no changes to analyse" (exit 0), exit 1 when any new violation.

- [ ] **Step 1: Write failing tests:** fixture repo with `origin/HEAD` set via a local bare remote: branch adding `api→data` under `allow api -> service` → stdout lists `closed:api src/api/x.py -> src/data/y.py`, exit 1; same repo, branch with no supported-file changes → exit 0; shallow clone → exit 2 with `shallow`; no `origin/HEAD` and no `--base` → exit 2 with `default branch unknown; pass --base`; PR that edits `policies/architecture.apl` → output contains `Policy files changed in this PR; current policies were applied`; running twice → identical stdout (REL-5).
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(cli): msentinel analyze — architecture engine end to end`

### Task 12: Offline check

**Files:**
- Create: `scripts/ethernet_test.sh`, `backend/ms-cli/tests/test_offline.py`

- [ ] **Step 1: Write the test** `test_analyze_runs_without_network`: run the CLI in a subprocess under `unshare -rn` (user + network namespace, no interfaces) when available, else skip with reason; assert exit code in {0,1} on the fixture.
- [ ] **Step 2: Run** → PASS (or SKIP with reason on hosts without unprivileged namespaces).
- [ ] **Step 3: Commit** `test: offline analyze check (REL-7)`
