
import re
from datetime import datetime
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


FORBIDDEN_METADATA_KEY_PARTS = {
    "apikey",
    "accesstoken",
    "refreshtoken",
    "password",
    "passwd",
    "secret",
    "credential",
    "privatekey",
    "connectionstring",
    "authorization",
}


def validate_metadata_security(value: dict[str, Any] | None):
    """Reject credentials and secrets in application metadata."""

    if value is None:
        return value

    def inspect(item: Any, path: str = "metadata") -> None:
        if isinstance(item, dict):
            for key, nested_value in item.items():
                normalized_key = re.sub(
                    r"[^a-z0-9]",
                    "",
                    str(key).lower(),
                )

                if any(
                    forbidden in normalized_key
                    for forbidden in FORBIDDEN_METADATA_KEY_PARTS
                ):
                    raise ValueError(
                        f"Sensitive metadata key '{path}.{key}' "
                        "is not allowed. Store credentials in a "
                        "dedicated secret-management system."
                    )

                inspect(nested_value, f"{path}.{key}")

        elif isinstance(item, list):
            for index, nested_value in enumerate(item):
                inspect(nested_value, f"{path}[{index}]")

    inspect(value)
    return value


def validate_capabilities(value: list[str] | None):
    """Normalize capabilities and reject invalid or duplicate entries."""

    if value is None:
        return value

    normalized = []

    for capability in value:
        capability = capability.strip().lower()

        if not capability:
            raise ValueError("Capabilities cannot contain blank values.")

        if len(capability) > 64:
            raise ValueError(
                "Capability names cannot exceed 64 characters."
            )

        if not re.fullmatch(r"[a-z][a-z0-9_]*", capability):
            raise ValueError(
                f"Invalid capability '{capability}'. "
                "Use lowercase letters, numbers, and underscores."
            )

        if capability in normalized:
            raise ValueError(
                f"Duplicate capability '{capability}' is not allowed."
            )

        normalized.append(capability)

    if len(normalized) > 50:
        raise ValueError("An application cannot have more than 50 capabilities.")

    return normalized


class ApplicationCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    application_id: str = Field(min_length=3, max_length=100)
    name: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=2000)

    application_version: str = Field(default="1.0.0", max_length=50)
    contract_version: str = Field(default="1.0", max_length=50)

    integration_type: str = Field(min_length=2, max_length=50)

    capabilities: list[str] = Field(
        default_factory=list,
        max_length=50,
    )

    status: Literal["registered", "active", "inactive"] = "registered"

    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("metadata")
    @classmethod
    def validate_metadata(cls, value: dict[str, Any]):
        return validate_metadata_security(value)

    @field_validator("capabilities")
    @classmethod
    def validate_application_capabilities(cls, value: list[str]):
        return validate_capabilities(value)


class ApplicationUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    name: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=2000)

    application_version: str | None = Field(default=None, max_length=50)
    contract_version: str | None = Field(default=None, max_length=50)

    integration_type: str | None = Field(
        default=None,
        min_length=2,
        max_length=50,
    )

    capabilities: list[str] | None = Field(
        default=None,
        max_length=50,
    )

    status: Literal["registered", "active", "inactive"] | None = None

    metadata: dict[str, Any] | None = None

    @field_validator("metadata")
    @classmethod
    def validate_metadata(cls, value: dict[str, Any] | None):
        return validate_metadata_security(value)

    @field_validator("capabilities")
    @classmethod
    def validate_application_capabilities(
        cls,
        value: list[str] | None,
    ):
        return validate_capabilities(value)


class ApplicationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    application_id: str
    name: str
    description: str
    application_version: str
    contract_version: str
    integration_type: str
    capabilities: list[str]
    status: str

    metadata: dict[str, Any] = Field(
        validation_alias="application_metadata",
        serialization_alias="metadata",
    )

    created_at: datetime
    updated_at: datetime
