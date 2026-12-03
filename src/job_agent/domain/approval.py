import hashlib
import hmac
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime


class ApprovalError(ValueError):
    """Raised when an application draft has not received valid explicit approval."""


def payload_digest(payload: Mapping[str, object]) -> str:
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


@dataclass
class ApplicationDraft:
    payload: Mapping[str, object]
    approved_digest: str | None = None
    approved_at: datetime | None = None

    def replace_payload(self, payload: Mapping[str, object]) -> None:
        self.payload = payload
        self.approved_digest = None
        self.approved_at = None

    def approve(self, *, explicit_confirmation: bool, expected_digest: str) -> None:
        current_digest = payload_digest(self.payload)
        if not explicit_confirmation:
            raise ApprovalError("Explicit user confirmation is required.")
        if not hmac.compare_digest(current_digest, expected_digest):
            raise ApprovalError(
                "The application changed; review the current draft before approving."
            )
        self.approved_digest = current_digest
        self.approved_at = datetime.now(UTC)

    def is_approved(self) -> bool:
        if self.approved_digest is None or self.approved_at is None:
            return False
        return hmac.compare_digest(self.approved_digest, payload_digest(self.payload))
