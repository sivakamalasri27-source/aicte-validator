import json
from pathlib import Path
import random
import time

from backend.app.config import (
    MOCK_AUTHORITY_DELAY_SECONDS,
    MOCK_AUTHORITY_OUTAGE_RATE,
    MOCK_AUTHORITY_REGISTRY_PATH,
    MOCK_AUTHORITY_SEED,
)

MOCK_SOURCE_LABEL = "MOCK AUTHORITY (simulated)"


class AuthorityNotFoundError(Exception):
    """Raised when a reference number is not present in the mock authority registry."""


class AuthorityUnavailableError(Exception):
    """Raised when the mock authority service simulates a temporary outage."""


class MockAuthorityService:
    """
    Simulated issuing-authority verification service for demonstration only.
    Real integration would require authorised government/authority API access.
    """

    def __init__(
        self,
        registry_path: Path = MOCK_AUTHORITY_REGISTRY_PATH,
        outage_rate: float = MOCK_AUTHORITY_OUTAGE_RATE,
        delay_seconds: float = MOCK_AUTHORITY_DELAY_SECONDS,
        seed: int = MOCK_AUTHORITY_SEED,
        records: list[dict] | None = None,
    ) -> None:
        self.registry_path = Path(registry_path)
        self.outage_rate = outage_rate
        self.delay_seconds = delay_seconds
        self._custom_records = records is not None
        self._rng = random.Random(seed)

        if records is not None:
            raw_records = records
        elif self.registry_path.is_file():
            raw_records = json.loads(self.registry_path.read_text(encoding="utf-8"))
        else:
            raw_records = []

        self._by_ref: dict[str, dict] = {
            rec["reference_number"]: rec for rec in raw_records if rec.get("reference_number")
        }

    def lookup(self, reference_number: str) -> dict:
        """Look up a document reference number in the mock authority registry."""
        if self.delay_seconds > 0:
            time.sleep(self.delay_seconds)

        if self._rng.random() < self.outage_rate:
            raise AuthorityUnavailableError(
                f"{MOCK_SOURCE_LABEL}: simulated temporary service outage."
            )

        record = self._by_ref.get(reference_number)
        if record is None:
            raise AuthorityNotFoundError(
                f"{MOCK_SOURCE_LABEL}: reference number '{reference_number}' not found."
            )

        result = dict(record)
        result["source"] = MOCK_SOURCE_LABEL
        return result
