"""Webhook secrets encrypted at rest with Fernet; the key lives outside the database (D-202)."""

from cryptography.fernet import Fernet


class SecretBox:
    def __init__(self, key: str) -> None:
        if not key:
            raise ValueError("MS_FERNET_KEY is not set; generate one with: ms-hosted new-key")
        self._fernet = Fernet(key.encode())

    @staticmethod
    def new_key() -> str:
        return Fernet.generate_key().decode()

    def seal(self, value: str) -> str:
        return self._fernet.encrypt(value.encode()).decode()

    def open(self, sealed: str) -> str:
        return self._fernet.decrypt(sealed.encode()).decode()
