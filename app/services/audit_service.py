import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any

from pydantic import ValidationError

from app.models.audit import AuditRecord

PROJECT_ROOT = Path(__file__).resolve().parents[2]
AUDIT_LOG_PATH = PROJECT_ROOT / "reports" / "release_audit.jsonl"

logger = logging.getLogger(__name__)
_audit_lock = Lock()


def record_release_decision(
    decision: dict[str, Any],
    use_case_id: str,
    experiment_id: str | None = None,
) -> dict[str, Any]:
    """Validate and append a release decision to the local audit log."""

    try:
        validated_record = AuditRecord.model_validate(
            {
                **decision,
                "timestamp": datetime.now(timezone.utc),
                "use_case_id": use_case_id,
                "experiment_id": experiment_id,
            }
        )
    except ValidationError as exc:
        raise ValueError("Invalid release audit record") from exc

    record = validated_record.model_dump(mode="json")

    AUDIT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

    with _audit_lock:
        with AUDIT_LOG_PATH.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, sort_keys=True, allow_nan=False) + "\n")

    return record


def list_release_decisions(
    use_case_id: str | None = None,
) -> list[dict[str, Any]]:
    """Return valid audit records, optionally filtered by use case."""

    if not AUDIT_LOG_PATH.is_file():
        return []

    records: list[dict[str, Any]] = []

    with _audit_lock:
        with AUDIT_LOG_PATH.open("r", encoding="utf-8") as file:
            for line_number, line in enumerate(file, start=1):
                if not line.strip():
                    continue

                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    logger.warning(
                        "Skipping malformed release audit record",
                        extra={"audit_line_number": line_number},
                    )
                    continue

                if not isinstance(record, dict) or not _is_valid_audit_record(
                    record
                ):
                    logger.warning(
                        "Skipping invalid release audit record",
                        extra={"audit_line_number": line_number},
                    )
                    continue

                if (
                    use_case_id is None
                    or record.get("use_case_id") == use_case_id
                ):
                    records.append(record)

    return records


def _is_valid_audit_record(record: dict[str, Any]) -> bool:
    """Validate an audit record, including legacy records without experiment IDs."""

    try:
        AuditRecord.model_validate(record)
    except ValidationError:
        return False

    return True