"""Canonical, transport-independent observations for image-to-png."""

from dataclasses import dataclass
from enum import Enum

from unfold_registry import Operation, get_operation, lookup_capability


SCHEMA_VERSION = 1
_OPERATION_ID = "image-to-png"
_MAX_METADATA_BYTES = (1 << 63) - 1
_TRUSTED_VALIDATION = object()


class CoreContractError(ValueError):
    """A value is outside the canonical Core contract."""


class ErrorCode(Enum):
    INVALID_INPUT = "invalid-input"
    CONVERSION_FAILED = "conversion-failed"
    INVALID_OUTPUT = "invalid-output"


class _CoreValue:
    __slots__ = ()

    def __bool__(self) -> bool:
        raise TypeError("Core metadata carries no decision")

    def __reduce_ex__(self, protocol: int) -> object:
        raise TypeError("Core values have no pickle representation")

    def __getstate__(self) -> object:
        raise TypeError("Core values have no state export")

    def __setstate__(self, state: object) -> None:
        raise TypeError("Core values have no state restoration")


def _validate_intent(
    schema_version: int, operation_id: str, input_family: str, output_format: str, source_suffix: str,
) -> Operation:
    if type(schema_version) is not int or schema_version != SCHEMA_VERSION:
        raise CoreContractError("Unsupported Core schema version")
    if type(operation_id) is not str or len(operation_id) != len(_OPERATION_ID) or operation_id != _OPERATION_ID:
        raise CoreContractError("Unsupported Core operation")
    operation = get_operation(operation_id)
    if (type(input_family) is not str or type(output_format) is not str
            or input_family != operation.input_family or output_format != operation.output_format):
        raise CoreContractError("Unsupported Core format pair")
    # Reuse the reviewed suffix vocabulary. The intent carries no transport choice.
    descriptor = lookup_capability(
        operation_id, input_family=input_family, output_format=output_format,
        surface="http", execution_mode="server",
    )
    if type(source_suffix) is not str or len(source_suffix) > 5 or source_suffix not in descriptor.input_extensions:
        raise CoreContractError("Unsupported source suffix")
    return operation


@dataclass(frozen=True, init=False)
class OperationIntent(_CoreValue):
    """V1 logical conversion request with a filename-routing hint."""

    __slots__ = ("schema_version", "operation_id", "input_family", "output_format", "source_suffix")
    schema_version: int
    operation_id: str
    input_family: str
    output_format: str
    source_suffix: str

    def __new__(
        cls, *, operation_id: str, input_family: str, output_format: str, source_suffix: str,
        schema_version: int = SCHEMA_VERSION,
    ) -> "OperationIntent":
        operation = _validate_intent(schema_version, operation_id, input_family, output_format, source_suffix)
        intent = super().__new__(cls)
        object.__setattr__(intent, "schema_version", schema_version)
        object.__setattr__(intent, "operation_id", operation.operation_id)
        object.__setattr__(intent, "input_family", operation.input_family)
        object.__setattr__(intent, "output_format", operation.output_format)
        object.__setattr__(intent, "source_suffix", source_suffix)
        return intent


def _require_intent(intent: OperationIntent) -> None:
    if type(intent) is not OperationIntent:
        raise CoreContractError("Expected a complete Core operation intent")
    try:
        fields = (intent.schema_version, intent.operation_id, intent.input_family,
                  intent.output_format, intent.source_suffix)
    except AttributeError:
        raise CoreContractError("Expected a complete Core operation intent") from None
    _validate_intent(*fields)


@dataclass(frozen=True, init=False)
class SuccessObservation(_CoreValue):
    """Metadata reported by an adapter that has already verified the output."""

    __slots__ = ("intent", "verified_format", "byte_length")
    intent: OperationIntent
    verified_format: str
    byte_length: int

    def __new__(
        cls, intent: OperationIntent, *, verified_format: str, byte_length: int, _validation: object = None,
    ) -> "SuccessObservation":
        if _validation is not _TRUSTED_VALIDATION:
            raise CoreContractError("Expected trusted output validation evidence")
        _require_intent(intent)
        if type(verified_format) is not str or verified_format != intent.output_format:
            raise CoreContractError("Verified format does not match the intent")
        if type(byte_length) is not int or not 1 <= byte_length <= _MAX_METADATA_BYTES:
            raise CoreContractError("Invalid observed byte length")
        observation = super().__new__(cls)
        object.__setattr__(observation, "intent", intent)
        object.__setattr__(observation, "verified_format", intent.output_format)
        object.__setattr__(observation, "byte_length", byte_length)
        return observation

    @classmethod
    def from_trusted_validation(
        cls, intent: OperationIntent, *, verified_format: str, byte_length: int,
    ) -> "SuccessObservation":
        """Only for an adapter that has validated actual bytes outside this package."""
        return cls(intent, verified_format=verified_format, byte_length=byte_length, _validation=_TRUSTED_VALIDATION)


@dataclass(frozen=True, init=False)
class FailureObservation(_CoreValue):
    """A closed semantic error with no output fields or raw exception details."""

    __slots__ = ("intent", "code")
    intent: OperationIntent
    code: ErrorCode

    def __new__(cls, intent: OperationIntent, *, code: ErrorCode) -> "FailureObservation":
        _require_intent(intent)
        if not any(code is member for member in ErrorCode):
            raise CoreContractError("Unsupported Core error code")
        observation = super().__new__(cls)
        object.__setattr__(observation, "intent", intent)
        object.__setattr__(observation, "code", code)
        return observation


OperationObservation = SuccessObservation | FailureObservation
