"""UnfoldIdentity v1 data contracts. Authentication stays with trusted callers."""

from enum import Enum
import re
from typing import ClassVar
from uuid import uuid4


class IdentityContractError(ValueError):
    """A value cannot be represented by this contract."""


class LegacyOwnerOutOfRange(IdentityContractError):
    """A verified positive owner is outside the V1 durable integer domain."""


class Transport(Enum):
    WEB = "web"
    TELEGRAM_BOT = "telegram-bot"
    TELEGRAM_MINI_APP = "telegram-mini-app"
    ANDROID = "android"
    IOS = "ios"


class IdentityScope(Enum):
    """Principal context only. No scope here grants any action or entitlement."""

    ACCOUNT = "account"
    ANONYMOUS_SESSION = "anonymous-session"
    LEGACY_TELEGRAM_OWNER = "legacy-telegram-owner"


_TELEGRAM_TRANSPORTS = (Transport.TELEGRAM_BOT, Transport.TELEGRAM_MINI_APP)
_MAX_LEGACY_OWNER = 2**63 - 1
_NAMESPACE = re.compile(r"[a-z][a-z0-9-]{0,31}")
_SUBJECT = re.compile(r"[A-Za-z0-9_-]{1,128}")
_TELEGRAM_SUBJECT = re.compile(r"[1-9][0-9]{0,18}")
_UUID4_HEX = re.compile(r"[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}")
_TRUSTED_ORIGIN = object()
_LEGACY_TELEGRAM_ORIGIN = object()


def _check_legacy_owner(owner_id: int) -> None:
    if type(owner_id) is not int or owner_id < 1:
        raise IdentityContractError("Invalid verified Telegram owner type or sign")
    if owner_id > _MAX_LEGACY_OWNER:
        raise LegacyOwnerOutOfRange("Verified owner exceeds the durable integer range")


class _IdentityValue:
    """Publish already validated fields together, once, in a single slot."""

    __slots__ = ("_fields",)
    _fields: tuple

    def _initialize(self, *fields: object) -> None:
        if hasattr(self, "_fields"):
            raise IdentityContractError("Identity value is already initialized")
        object.__setattr__(self, "_fields", fields)

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"

    def __eq__(self, other: object) -> bool:
        return type(other) is type(self) and self._fields == other._fields

    def __hash__(self) -> int:
        return hash((type(self), self._fields))

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("Identity values are immutable")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("Identity values are immutable")

    def __reduce__(self) -> object:
        raise TypeError("Identity values cannot be serialized")

    def __reduce_ex__(self, protocol: int) -> object:
        raise TypeError("Identity values cannot be serialized")

    def __getstate__(self) -> object:
        raise TypeError("Identity value state cannot be exported")

    def __setstate__(self, state: object) -> None:
        raise TypeError("Identity value state cannot be restored")


def _read_fields(value: object, expected_type: type[_IdentityValue], count: int) -> tuple:
    if type(value) is expected_type:
        fields = getattr(value, "_fields", None)
        if type(fields) is tuple and len(fields) == count:
            return fields
    raise IdentityContractError("Expected a complete value of the required identity type")


def _check_uuid4(value: str) -> None:
    if type(value) is not str or len(value) != 32 or not _UUID4_HEX.fullmatch(value):
        raise IdentityContractError("Invalid opaque identity reference")


class _OpaqueReference(_IdentityValue):
    __slots__ = ()

    def __init__(self, value: str) -> None:
        _check_uuid4(value)
        self._initialize(value)

    @property
    def value(self) -> str:
        return self._fields[0]


def _canonical_value(reference: object, reference_type: type[_OpaqueReference]) -> str:
    (value,) = _read_fields(reference, reference_type, 1)
    _check_uuid4(value)
    return value


class AccountRef(_OpaqueReference):
    """Stable internal account identifier."""

    __slots__ = ()


class AccountSessionRef(_OpaqueReference):
    """Identifier for a future verified account session."""

    __slots__ = ()


class AnonymousSessionRef(_OpaqueReference):
    """Anonymous session identifier in a separate equality and wire domain."""

    __slots__ = ()


IdentityRef = AccountRef | AccountSessionRef | AnonymousSessionRef
_REFERENCE_TYPES = {
    "account": AccountRef,
    "account-session": AccountSessionRef,
    "anonymous-session": AnonymousSessionRef,
}
_PREFIX = "unfold-id:v1:"
_MAX_REF_LENGTH = len(_PREFIX) + len("anonymous-session:") + 32


def allocate_account_reference() -> AccountRef:
    """Trusted allocation only. No account record or binding is created."""
    return AccountRef(uuid4().hex)


def encode_reference(reference: IdentityRef) -> str:
    """Encode a private opaque reference. Principals and external data are excluded."""
    for kind, reference_type in _REFERENCE_TYPES.items():
        if type(reference) is reference_type:
            return f"{_PREFIX}{kind}:{_canonical_value(reference, reference_type)}"
    raise IdentityContractError("Unsupported identity reference type")


def parse_reference(encoded: str) -> IdentityRef:
    """Parse a canonical reference without verifying or resolving any identity."""
    if type(encoded) is not str or len(encoded) > _MAX_REF_LENGTH or not encoded.startswith(_PREFIX):
        raise IdentityContractError("Unsupported identity reference envelope")
    kind, separator, value = encoded[len(_PREFIX):].partition(":")
    if not separator or kind not in _REFERENCE_TYPES:
        raise IdentityContractError("Unsupported identity reference kind")
    return _REFERENCE_TYPES[kind](value)


def _check_external_fields(namespace: str, subject: str) -> None:
    if type(namespace) is not str or len(namespace) > 32 or not _NAMESPACE.fullmatch(namespace):
        raise IdentityContractError("Invalid external namespace")
    if type(subject) is not str or len(subject) > 128 or not _SUBJECT.fullmatch(subject):
        raise IdentityContractError("Invalid external subject")
    if namespace == "telegram":
        if not _TELEGRAM_SUBJECT.fullmatch(subject):
            raise IdentityContractError("Invalid canonical Telegram subject")
        _check_legacy_owner(int(subject))


class ExternalSubjectRef(_IdentityValue):
    """A provider-scoped key. Its shape carries no verification evidence."""

    __slots__ = ()

    def __init__(self, namespace: str, subject: str) -> None:
        _check_external_fields(namespace, subject)
        self._initialize(namespace, subject)

    @property
    def namespace(self) -> str:
        return self._fields[0]

    @property
    def subject(self) -> str:
        return self._fields[1]


def _check_external_reference(reference: ExternalSubjectRef) -> None:
    namespace, subject = _read_fields(reference, ExternalSubjectRef, 2)
    _check_external_fields(namespace, subject)


def _check_verified_fields(reference: ExternalSubjectRef, transport: Transport, origin: object) -> None:
    if type(transport) is not Transport or (
        origin is not _TRUSTED_ORIGIN and origin is not _LEGACY_TELEGRAM_ORIGIN
    ):
        raise IdentityContractError("Expected trusted external verification output")
    _check_external_reference(reference)
    telegram = origin is _LEGACY_TELEGRAM_ORIGIN
    if (reference.namespace == "telegram") != telegram or (transport in _TELEGRAM_TRANSPORTS) != telegram:
        raise IdentityContractError("Expected a supported verifier output path")


class VerifiedExternalSubject(_IdentityValue):
    """In-process assertion from trusted verification output."""

    __slots__ = ()

    def __init__(self, reference: ExternalSubjectRef, transport: Transport, _origin: object = None) -> None:
        _check_verified_fields(reference, transport, _origin)
        self._initialize(reference, transport, _origin)

    @property
    def reference(self) -> ExternalSubjectRef:
        return self._fields[0]

    @property
    def transport(self) -> Transport:
        return self._fields[1]

    @classmethod
    def from_trusted_verifier(
        cls, reference: ExternalSubjectRef, transport: Transport
    ) -> "VerifiedExternalSubject":
        """Future seam for trusted verification. Telegram uses the legacy adapter."""
        return cls(reference, transport, _TRUSTED_ORIGIN)


def _check_telegram_owner_fields(owner_id: int, transport: Transport) -> None:
    _check_legacy_owner(owner_id)
    if type(transport) is not Transport or transport not in _TELEGRAM_TRANSPORTS:
        raise IdentityContractError("Invalid verified Telegram transport")


class LegacyTelegramOwner(_IdentityValue):
    """Existing owner from a successful V1 verifier, retained exactly as an int."""

    __slots__ = ()
    scope: ClassVar[IdentityScope] = IdentityScope.LEGACY_TELEGRAM_OWNER
    __eq__ = object.__eq__
    __hash__ = object.__hash__

    def __init__(self, owner_id: int, transport: Transport) -> None:
        _check_telegram_owner_fields(owner_id, transport)
        self._initialize(owner_id, transport)

    @property
    def owner_id(self) -> int:
        return self._fields[0]

    @property
    def transport(self) -> Transport:
        return self._fields[1]

    def external_subject(self) -> VerifiedExternalSubject:
        owner_id, transport = _read_fields(self, LegacyTelegramOwner, 2)
        _check_telegram_owner_fields(owner_id, transport)
        reference = ExternalSubjectRef("telegram", str(owner_id))
        return VerifiedExternalSubject(reference, transport, _LEGACY_TELEGRAM_ORIGIN)


def read_verified_telegram_owner(owner_id: int, *, transport: Transport) -> LegacyTelegramOwner:
    """Adapt only an owner already returned by successful V1 verification."""
    return LegacyTelegramOwner(owner_id, transport)


class AuthenticatedAccount(_IdentityValue):
    """Account context produced by a future trusted session verifier."""

    __slots__ = ()
    scope: ClassVar[IdentityScope] = IdentityScope.ACCOUNT

    def __init__(
        self, account: AccountRef, session: AccountSessionRef, transport: Transport, _origin: object = None
    ) -> None:
        if _origin is not _TRUSTED_ORIGIN or type(transport) is not Transport:
            raise IdentityContractError("Expected trusted account session verification")
        _canonical_value(account, AccountRef)
        _canonical_value(session, AccountSessionRef)
        self._initialize(account, session, transport)

    @property
    def account(self) -> AccountRef:
        return self._fields[0]

    @property
    def session(self) -> AccountSessionRef:
        return self._fields[1]

    @property
    def transport(self) -> Transport:
        return self._fields[2]

    @classmethod
    def from_trusted_session(
        cls, account: AccountRef, session: AccountSessionRef, transport: Transport
    ) -> "AuthenticatedAccount":
        """Only for a verifier that has already checked this session/account pair."""
        return cls(account, session, transport, _TRUSTED_ORIGIN)


class AnonymousSession(_IdentityValue):
    """Anonymous Web session context with no account identity."""

    __slots__ = ()
    transport: ClassVar[Transport] = Transport.WEB
    scope: ClassVar[IdentityScope] = IdentityScope.ANONYMOUS_SESSION

    def __init__(self, session: AnonymousSessionRef) -> None:
        _canonical_value(session, AnonymousSessionRef)
        self._initialize(session)

    @property
    def session(self) -> AnonymousSessionRef:
        return self._fields[0]


class BindingState(Enum):
    ACTIVE = "active"
    REVOKED = "revoked"


def _check_binding_fields(subject: ExternalSubjectRef, account: AccountRef, state: BindingState) -> None:
    if type(state) is not BindingState:
        raise IdentityContractError("Invalid external binding state")
    _check_external_reference(subject)
    _canonical_value(account, AccountRef)


class SubjectBinding(_IdentityValue):
    """One row from a future authoritative mapping snapshot."""

    __slots__ = ()

    def __init__(self, subject: ExternalSubjectRef, account: AccountRef, state: BindingState) -> None:
        _check_binding_fields(subject, account, state)
        self._initialize(subject, account, state)

    @property
    def subject(self) -> ExternalSubjectRef:
        return self._fields[0]

    @property
    def account(self) -> AccountRef:
        return self._fields[1]

    @property
    def state(self) -> BindingState:
        return self._fields[2]


def resolve_account_reference(
    verified: VerifiedExternalSubject, candidates: tuple[SubjectBinding, ...]
) -> AccountRef | None:
    """Evaluate a trusted complete snapshot. No lookup or authorization is performed."""
    reference, transport, origin = _read_fields(verified, VerifiedExternalSubject, 3)
    _check_verified_fields(reference, transport, origin)
    if type(candidates) is not tuple or len(candidates) != 1:
        return None
    try:
        subject, account, state = _read_fields(candidates[0], SubjectBinding, 3)
        _check_binding_fields(subject, account, state)
    except IdentityContractError:
        return None
    if state is BindingState.ACTIVE and subject == reference:
        return account
    return None
