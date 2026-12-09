"""ModelStorePort (CD-5): saving, activating and loading risk models (D-197, D-217, D-241)."""

from typing import Protocol, runtime_checkable

from ms_core.domain.risk.model import RiskModel


@runtime_checkable
class ModelStorePort(Protocol):
    def save(self, model: RiskModel, run_info: dict) -> None: ...

    def load(self, version: str) -> RiskModel: ...

    def activate(self, version: str) -> None: ...

    def load_active(self) -> RiskModel | None: ...

    def load_baseline(self) -> RiskModel: ...

    def list_versions(self) -> list[str]: ...
