"""ModelStorePort (CD-5): saving, activating and loading risk models (D-197, D-217, D-241)."""

from typing import Protocol, runtime_checkable

from ms_core.domain.risk.model import RiskModel


@runtime_checkable
class ModelRegistry(Protocol):
    """Which model version is active, and every model's status (D-267: in the CLI, the
    ``risk_models`` table; switched in one transaction)."""

    def active_version(self) -> str | None: ...

    def record_model(
        self,
        model: RiskModel,
        status: str,
        reason: str | None,
        model_path: str,
        calibration_path: str | None,
    ) -> None: ...

    def set_active(self, version: str) -> None: ...


@runtime_checkable
class ModelStorePort(Protocol):
    def save(self, model: RiskModel, run_info: dict) -> None: ...

    def load(self, version: str) -> RiskModel: ...

    def activate(self, version: str) -> None: ...

    def load_active(self) -> RiskModel | None: ...

    def active_version(self) -> str | None: ...

    def load_baseline(self) -> RiskModel: ...

    def list_versions(self) -> list[str]: ...
