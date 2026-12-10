"""An in-memory ModelRegistry for tests and callers without a database (scripts, Plan 04 until
PostgreSQL). The CLI uses SqliteResultStore, which persists the same information (D-267)."""

from ms_core.domain.risk.model import RiskModel


class InMemoryModelRegistry:
    def __init__(self) -> None:
        self.status: dict[str, str] = {}
        self.reasons: dict[str, str | None] = {}

    def active_version(self) -> str | None:
        return next((v for v, s in self.status.items() if s == "active"), None)

    def record_model(
        self,
        model: RiskModel,
        status: str,
        reason: str | None,
        model_path: str,
        calibration_path: str | None,
    ) -> None:
        if self.status.get(model.version) == "active":
            return  # re-saving the active version changes nothing
        for version, current in self.status.items():
            if current == "uncalibrated" and version != model.version:
                self.status[version] = "retired"  # SD-3: a newer model was saved
        self.status[model.version] = status
        self.reasons[model.version] = reason

    def set_active(self, version: str) -> None:
        for v, s in self.status.items():
            if s == "active" and v != version:
                self.status[v] = "retired"
        self.status[version] = "active"
