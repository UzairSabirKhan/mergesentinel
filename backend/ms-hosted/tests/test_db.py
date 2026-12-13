"""Tables and secrets for the hosted demo slice (design note; D-196, D-202, D-269)."""

import pytest
from cryptography.fernet import InvalidToken
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from ms_hosted.db import PrEvent, Repository, make_engine
from ms_hosted.secrets import SecretBox


def test_tables_and_event_key(tmp_path) -> None:
    engine = make_engine(f"sqlite:///{tmp_path / 'h.db'}")
    with Session(engine) as s:
        s.add(
            Repository(
                id="r1",
                tenant_id="org_1",
                full_name="o/httpx",
                default_branch="master",
                clone_path="/c",
                admin_user_id="user_1",
                webhook_secret="enc",
            )
        )
        s.commit()
        event = dict(
            repository_id="r1",
            pull_request_id=7,
            number=3,
            head_sha="a" * 40,
            event_type="pull_request",
            action="opened",
        )
        s.add(PrEvent(**event))
        s.commit()
        s.add(PrEvent(**event))  # D-269: the same (PR, head, type, action) is recorded once
        with pytest.raises(IntegrityError):
            s.commit()


def test_secret_box_round_trip() -> None:
    key = SecretBox.new_key()
    box = SecretBox(key)
    sealed = box.seal("webhook-secret")
    assert sealed != "webhook-secret" and box.open(sealed) == "webhook-secret"
    with pytest.raises(InvalidToken):
        SecretBox(SecretBox.new_key()).open(sealed)
