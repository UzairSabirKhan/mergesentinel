"""ms-hosted command line: onboard prints the manual webhook steps when registration failed."""

from ms_hosted import cli
from ms_hosted.onboard import OnboardError, OnboardResult


def test_onboard_prints_manual_webhook_steps(monkeypatch, capsys) -> None:
    seen = {}

    def fake(full_name, admin, tenant, **kwargs):
        seen.update(full_name=full_name, admin=admin, tenant=tenant)
        return OnboardResult("r1", "https://x/webhooks/github/r1", "s3cret", 42, "baseline")

    monkeypatch.setattr(cli, "onboard", fake)
    monkeypatch.setattr(cli, "_services", lambda settings: {})
    monkeypatch.setenv("MS_FERNET_KEY", "k")
    assert cli.main(["onboard", "encode/httpx", "--admin", "user_1", "--tenant", "org_1"]) == 0
    out = capsys.readouterr().out
    assert seen == {"full_name": "encode/httpx", "admin": "user_1", "tenant": "org_1"}
    assert "42 integration commits" in out and "Payload URL: https://x/webhooks/github/r1" in out
    assert "Secret: s3cret" in out and "Content type: application/json" in out


def test_onboard_error_exits_2(monkeypatch, capsys) -> None:
    def fail(*args, **kwargs):
        raise OnboardError("clone failed: denied")

    monkeypatch.setattr(cli, "onboard", fail)
    monkeypatch.setattr(cli, "_services", lambda settings: {})
    assert cli.main(["onboard", "a/b", "--admin", "u", "--tenant", "t"]) == 2
    assert "clone failed: denied" in capsys.readouterr().err


def test_new_key_prints_a_fernet_key(capsys) -> None:
    from cryptography.fernet import Fernet

    assert cli.main(["new-key"]) == 0
    Fernet(capsys.readouterr().out.strip().encode())
