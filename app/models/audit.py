
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.release import ReleaseDecision


class AuditRecord(ReleaseDecision):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    timestamp: datetime
    use_case_id: str = Field(min_length=1, max_length=100)
