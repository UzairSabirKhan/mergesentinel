"""CLI storage: SQLite results and models in .git/mergesentinel/ (Plan 03 Task 6; SDD 3.5.6;
D-197, D-266, D-267)."""

import sqlite3
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
from ms_core.domain.debt.cdi import CdiCalculator, CdiDeltas
from ms_core.ports.models import ModelRegistry
from ms_core.ports.results import MergeRecord, ResultStorePort, ViolationEdge

from ms_cli.repo import git_common_dir
from ms_cli.storage import SqliteResultStore, UnsupportedSchema, open_storage

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def store(tmp_path: Path) -> SqliteResultStore:
    return SqliteResultStore(tmp_path / "results.db")


def test_store_satisfies_ports(tmp_path: Path) -> None:
    s = store(tmp_path)
    assert isinstance(s, ResultStorePort)
    assert isinstance(s, ModelRegistry)


def test_schema_created_with_meta_and_partial_indexes(tmp_path: Path) -> None:
    store(tmp_path)
    db = sqlite3.connect(tmp_path / "results.db")
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {
        "meta", "reports", "report_violations", "merge_records", "merge_cdi", "cdi_parameters",
        "violation_edges", "erosion_states", "training_runs", "risk_models",
    } <= tables  # fmt: skip
    assert db.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone() == (
        "2",
    )  # 2: lines_changed (pre-demo design §1)
    partial = {
        r[0]
        for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND sql LIKE '%WHERE%'"
        )
    }
    assert {"one_active_model", "one_running_training", "one_open_edge"} <= partial


def test_one_active_model(tmp_path: Path) -> None:
    s = store(tmp_path)
    from tests.fixtures import stub_model  # small RiskModel stand-ins

    a, b = stub_model("m-aaaaaaaaaaaa"), stub_model("m-bbbbbbbbbbbb")
    s.record_model(a, "training", None, "models/a/model.json", "models/a/calibration.json")
    s.record_model(b, "training", None, "models/b/model.json", "models/b/calibration.json")
    s.set_active(a.version)
    s.set_active(b.version)
    db = sqlite3.connect(tmp_path / "results.db")
    rows = dict(db.execute("SELECT version, status FROM risk_models"))
    assert rows == {a.version: "retired", b.version: "active"}
    assert s.active_version() == b.version
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE risk_models SET status='active' WHERE version=?", (a.version,))


def test_save_merge_and_resolve_edge(tmp_path: Path) -> None:
    s = store(tmp_path)
    one = MergeRecord("c1", "c0", T0, CdiDeltas(1.0, 1.0, 0.0, 1.0))
    edge = ViolationEdge("deny:api->data", "api/a.py", "data/d.py", "api", "data", "high", "c1")
    s.save_merge(one, [edge], [])
    assert s.last_recorded_commit() == "c1"
    assert s.find_merge("c1") == one
    two = MergeRecord("c2", "c1", T0.replace(day=2), CdiDeltas(0.0, -1.0, 0.0, 0.0))
    s.save_merge(two, [], [edge.identity()])
    assert [m.sha for m in s.history()] == ["c1", "c2"]
    assert s.edges() == [ViolationEdge(*edge.identity(), "api", "data", "high", "c1", "c2")]
    s.save_merge(two, [], [])  # recording the same merge again changes nothing
    assert [m.sha for m in s.history()] == ["c1", "c2"]


def test_cdi_parameters_and_history(tmp_path: Path) -> None:
    s = store(tmp_path)
    calc = CdiCalculator()
    deltas = [CdiDeltas(float(i), 0.0, 0.0, 0.0) for i in range(3)]
    for i, d in enumerate(deltas):
        s.save_merge(MergeRecord(f"c{i}", f"p{i}", T0.replace(day=i + 1), d), [], [])
    assert s.current_cdi_parameters() is None
    params = calc.parameters_from(deltas)
    pid = s.save_cdi_parameters(params)
    assert s.current_cdi_parameters() == (pid, params)
    for i, d in enumerate(deltas):
        s.save_merge_cdi(f"c{i}", calc.compute(d, params), pid)
    assert [(sha, round(v, 6)) for sha, _, v in s.cdi_history()] == [
        (f"c{i}", round(calc.compute(d, params).value, 6)) for i, d in enumerate(deltas)
    ]
    s.set_degradation_state("c2", "stable")
    assert s.find_merge("c2").degradation_state == "stable"


def test_unknown_schema_version_refused(tmp_path: Path) -> None:
    store(tmp_path)
    db = sqlite3.connect(tmp_path / "results.db")
    db.execute("UPDATE meta SET value='9' WHERE key='schema_version'")
    db.commit()
    with pytest.raises(UnsupportedSchema) as info:
        store(tmp_path)
    path = tmp_path / "results.db"
    assert str(info.value) == (
        f"results database schema 9 is not supported; delete {path} and run msentinel retrain"
    )


def test_foreign_keys_on(tmp_path: Path) -> None:
    s = store(tmp_path)
    assert s.connection.execute("PRAGMA foreign_keys").fetchone() == (1,)


def test_default_location_uses_git_common_dir(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@e", "commit", "-q",
         "--allow-empty", "-m", "init"],
        check=True,
    )  # fmt: skip
    subprocess.run(
        ["git", "-C", str(repo), "worktree", "add", "-q", str(tmp_path / "wt")], check=True
    )
    main_dir, wt_dir = git_common_dir(repo), git_common_dir(tmp_path / "wt")
    assert main_dir == wt_dir == (repo / ".git").resolve()
    results, models = open_storage(main_dir, None)
    assert results.path == main_dir / "mergesentinel" / "results.db"
    assert results.path.exists()
    other, _ = open_storage(main_dir, tmp_path / "elsewhere")
    assert other.path == tmp_path / "elsewhere" / "results.db"


def test_unreadable_database_gives_delete_advice(tmp_path: Path) -> None:
    """A file that is not SQLite, or a SQLite file not made by msentinel, gets the same
    delete-and-retrain advice as a wrong schema version (final review M6)."""
    garbage = tmp_path / "garbage.db"
    garbage.write_bytes(b"this is not a database" * 100)
    with pytest.raises(UnsupportedSchema) as exc:
        SqliteResultStore(garbage)
    assert str(exc.value).startswith("results database cannot be used (")
    assert str(exc.value).endswith(f"delete {garbage} and run msentinel retrain")
    foreign = tmp_path / "foreign.db"
    sqlite3.connect(foreign).executescript("CREATE TABLE reports (x); ")
    with pytest.raises(UnsupportedSchema) as exc:
        SqliteResultStore(foreign)
    assert str(exc.value).endswith(f"delete {foreign} and run msentinel retrain")


def test_lines_changed_round_trip(tmp_path: Path) -> None:
    from datetime import UTC, datetime

    from ms_core.domain.debt.cdi import CdiDeltas
    from ms_core.ports.results import MergeRecord

    from ms_cli.storage import SCHEMA_VERSION

    assert SCHEMA_VERSION == "2"  # merge_records.lines_changed (pre-demo design §1)
    store = SqliteResultStore(tmp_path / "r.db")
    when = datetime(2024, 1, 1, tzinfo=UTC)
    store.save_merge(MergeRecord("a" * 40, "b" * 40, when, CdiDeltas(1, 0, 0, 0), None, 17), [], [])
    assert store.find_merge("a" * 40).lines_changed == 17
    assert [m.lines_changed for m in store.history()] == [17]
