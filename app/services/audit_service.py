import math
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
AUDIT_LOG_PATH = PROJECT_ROOT / "reports" / "release_audit.jsonl"

logger = logging.getLogger(__name__)
_audit_lock = Lock()


def record_release_decision(
    decision: dict[str, Any],
    use_case_id: str,
) -> dict[str, Any]:
    """Append a release decision to the local audit log."""
    AUDIT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "use_case_id": use_case_id,
        "candidate_id": decision["candidate_id"],
        "decision": decision["decision"],
        "reasons": decision["reasons"],
        "checks": decision["checks"],
        "evaluated_metrics": decision["evaluated_metrics"],
    }

    with _audit_lock:
        with AUDIT_LOG_PATH.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, sort_keys=True) + "\n")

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

                if not isinstance(record, dict) or not _is_valid_audit_record(record):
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
    """Validate the structure and types of a release audit record."""
    required_string_fields = (
        "timestamp",
        "use_case_id",
        "candidate_id",
    )

    if any(
        not isinstance(record.get(field), str)
        or not record[field].strip()
        for field in required_string_fields
    ):
        return False

    if record.get("decision") not in ("approved", "rejected"):
        return False

    reasons = record.get("reasons")
    if not isinstance(reasons, list) or not all(
        isinstance(reason, str) for reason in reasons
    ):
        return False

    checks = record.get("checks")
    if not isinstance(checks, dict) or not all(
        isinstance(value, bool) for value in checks.values()
    ):
        return False

    metrics = record.get("evaluated_metrics")
    if not isinstance(metrics, dict) or not all(
        value is None
        or (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
        )
        for value in metrics.values()
    ):
        return False

    return True

def test_record_release_decision_rejects_invalid_decision(
    tmp_path, monkeypatch
):
    audit_path = tmp_path / "release_audit.jsonl"
    monkeypatch.setattr(audit_service, "AUDIT_LOG_PATH", audit_path)

    with pytest.raises(ValueError, match="Invalid release audit record"):
        audit_service.record_release_decision(
            decision={
                "candidate_id": "candidate-invalid",
                "decision": "permitted",
                "reasons": [],
                "checks": {},
                "evaluated_metrics": {},
            },
            use_case_id="customer-feedback",
        )

    assert not audit_path.exists()


def test_audit_history_skips_non_finite_metrics(
    tmp_path, monkeypatch
):
    audit_path = tmp_path / "release_audit.jsonl"
    monkeypatch.setattr(audit_service, "AUDIT_LOG_PATH", audit_path)

    invalid_record = {
        "timestamp": "2026-10-11T10:00:00+00:00",
        "use_case_id": "customer-feedback",
        "candidate_id": "candidate-invalid",
        "decision": "approved",
        "reasons": [],
        "checks": {"safety": True},
        "evaluated_metrics": {"average_safety_score": float("nan")},
    }

    audit_path.write_text(
        json.dumps(invalid_record) + "\n",
        encoding="utf-8",
    )

    assert audit_service.list_release_decisions() == []
