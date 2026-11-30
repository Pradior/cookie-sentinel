import json
import os
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet

from .config import VAULT_DIR, DATA_DIR, STATUS_FILE


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Vault:
    def __init__(self):
        self._key = self._resolve_key()
        self.cipher = Fernet(self._key)

    @staticmethod
    def _resolve_key() -> bytes:
        env_key = os.getenv("VAULT_KEY", "").strip()
        if env_key:
            return env_key.encode("ascii")
        key_file = DATA_DIR / "vault.key"
        if key_file.exists():
            return key_file.read_text(encoding="ascii").strip().encode("ascii")
        key = Fernet.generate_key()
        key_file.write_text(key.decode("ascii"), encoding="ascii")
        try:
            os.chmod(key_file, 0o600)
        except OSError:
            pass
        return key

    def _path(self, site_id: str) -> Path:
        return VAULT_DIR / f"{site_id}.enc"

    def save(self, site_id: str, payload: dict) -> None:
        record = dict(payload)
        record["site_id"] = site_id
        record["updated_at"] = _now()
        blob = json.dumps(record, ensure_ascii=False).encode("utf-8")
        self._path(site_id).write_bytes(self.cipher.encrypt(blob))

    def load(self, site_id: str) -> dict | None:
        path = self._path(site_id)
        if not path.exists():
            return None
        try:
            raw = self.cipher.decrypt(path.read_bytes())
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return None

    def delete(self, site_id: str) -> None:
        path = self._path(site_id)
        if path.exists():
            path.unlink()

    def has(self, site_id: str) -> bool:
        return self._path(site_id).exists()

    def list_ids(self) -> list[str]:
        return sorted(p.stem for p in VAULT_DIR.glob("*.enc"))

    def read_status(self) -> dict:
        if not STATUS_FILE.exists():
            return {}
        try:
            return json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def write_status(self, status: dict) -> None:
        STATUS_FILE.write_text(
            json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def update_status(self, site_id: str, result: dict) -> None:
        status = self.read_status()
        status[site_id] = {**result, "checked_at": _now()}
        self.write_status(status)
