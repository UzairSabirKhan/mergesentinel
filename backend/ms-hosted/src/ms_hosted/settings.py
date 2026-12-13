"""Configuration from environment variables only; nothing secret is read from files in the repo."""

import os
from dataclasses import dataclass, field
from pathlib import Path


def _list(value: str) -> tuple[str, ...]:
    return tuple(v.strip() for v in value.split(",") if v.strip())


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///./ms-hosted.db"
    data_dir: Path = Path("./ms-hosted-data")
    fernet_key: str = ""  # MS_FERNET_KEY: encrypts webhook secrets at rest (D-202)
    public_url: str = "http://localhost:8000"  # where GitHub reaches the webhook receiver
    dashboard_origins: tuple[str, ...] = ("http://localhost:3000",)
    clerk_secret_key: str = ""  # Backend API: the onboarding admin's GitHub token (D-204)
    clerk_jwt_key: str = ""  # PEM public key: networkless session-token verification
    clerk_authorized_parties: tuple[str, ...] = field(default=("http://localhost:3000",))
    github_api_url: str = "https://api.github.com"
    lease_seconds: int = 600

    @classmethod
    def from_env(cls) -> Settings:
        env = os.environ
        origins = _list(env.get("DASHBOARD_ORIGINS", "http://localhost:3000"))
        return cls(
            database_url=env.get("DATABASE_URL", cls.database_url),
            data_dir=Path(env.get("MS_DATA_DIR", str(cls.data_dir))),
            fernet_key=env.get("MS_FERNET_KEY", ""),
            public_url=env.get("PUBLIC_URL", cls.public_url).rstrip("/"),
            dashboard_origins=origins,
            clerk_secret_key=env.get("CLERK_SECRET_KEY", ""),
            clerk_jwt_key=env.get("CLERK_JWT_KEY", "").replace("\\n", "\n"),
            clerk_authorized_parties=_list(env.get("CLERK_AUTHORIZED_PARTIES", ",".join(origins))),
            github_api_url=env.get("GITHUB_API_URL", cls.github_api_url).rstrip("/"),
            lease_seconds=int(env.get("MS_LEASE_SECONDS", cls.lease_seconds)),
        )
