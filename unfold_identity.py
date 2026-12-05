"""UnfoldIdentity v1 data contracts. Authentication stays with trusted callers."""

from dataclasses import InitVar, dataclass, field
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


def _check_legacy_owner(owner_id: int) -> None:
    if type(owner_id) is not int or owner_id < 1:
        raise IdentityContractError("Invalid verified Telegram owner type or sign")
    if owner_id > _MAX_LEGACY_OWNER:
        raise LegacyOwnerOutOfRange("Verified owner exceeds the durable integer range")


@dataclass(frozen=True, slots=True)
class _OpaqueReference:
    value: str = field(repr=False)

    def __post_init__(self) -> None:
        if type(self.value) is not str or len(self.value) != 32 or not _UUID4_HEX.fullmatch(self.value):
            raise IdentityContractError("Invalid opaque identity reference")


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
            return f"{_PREFIX}{kind}:{reference.value}"
    raise IdentityContractError("Unsupported identity reference type")


def parse_reference(encoded: str) -> IdentityRef:
    """Parse a canonical reference without verifying or resolving any identity."""
    if type(encoded) is not str or len(encoded) > _MAX_REF_LENGTH or not encoded.startswith(_PREFIX):
        raise IdentityContractError("Unsupported identity reference envelope")
    kind, separator, value = encoded[len(_PREFIX):].partition(":")
    if not separator or kind not in _REFERENCE_TYPES:
        raise IdentityContractError("Unsupported identity reference kind")
    return _REFERENCE_TYPES[kind](value)


class _PrivateValue:
    """In-process data with no implicit representation or pickle protocol."""

    __slots__ = ()

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("Private identity values are immutable")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("Private identity values are immutable")

    def __reduce_ex__(self, protocol: int) -> object:
        raise TypeError("Private identity values cannot be serialized")


class ExternalSubjectRef(_PrivateValue):
    """A provider-scoped key. Its shape carries no verification evidence."""

    __slots__ = ("namespace", "subject")
    namespace: str
    subject: str

    def __init__(self, namespace: str, subject: str) -> None:
        if type(namespace) is not str or len(namespace) > 32 or not _NAMESPACE.fullmatch(namespace):
            raise IdentityContractError("Invalid external namespace")
        if type(subject) is not str or len(subject) > 128 or not _SUBJECT.fullmatch(subject):
            raise IdentityContractError("Invalid external subject")
        if namespace == "telegram":
            if not _TELEGRAM_SUBJECT.fullmatch(subject):
                raise IdentityContractError("Invalid canonical Telegram subject")
            _check_legacy_owner(int(subject))
        object.__setattr__(self, "namespace", namespace)
        object.__setattr__(self, "subject", subject)

    def __eq__(self, other: object) -> bool:
        return (
            type(other) is ExternalSubjectRef
            and self.namespace == other.namespace
            and self.subject == other.subject
        )

    def __hash__(self) -> int:
        return hash((self.namespace, self.subject))


@dataclass(frozen=True, slots=True)
class VerifiedExternalSubject:
    """In-process assertion from trusted verification output."""

    reference: ExternalSubjectRef
    transport: Transport
    _origin: InitVar[object] = None

    def __post_init__(self, _origin: object) -> None:
        if (_origin is not _TRUSTED_ORIGIN or type(self.reference) is not ExternalSubjectRef
                or type(self.transport) is not Transport):
            raise IdentityContractError("Expected trusted external verification output")

    @classmethod
    def from_trusted_verifier(
        cls, reference: ExternalSubjectRef, transport: Transport
    ) -> "VerifiedExternalSubject":
        """Future seam for trusted verification. Telegram uses the legacy adapter."""
        if (type(reference) is not ExternalSubjectRef or reference.namespace == "telegram"
                or type(transport) is not Transport or transport in _TELEGRAM_TRANSPORTS):
            raise IdentityContractError("Expected a supported verifier output path")
        return cls(reference, transport, _TRUSTED_ORIGIN)


class LegacyTelegramOwner(_PrivateValue):
    """Existing owner from a successful V1 verifier, retained exactly as an int."""

    __slots__ = ("owner_id", "transport")
    owner_id: int
    transport: Transport
    scope: ClassVar[IdentityScope] = IdentityScope.LEGACY_TELEGRAM_OWNER

    def __init__(self, owner_id: int, transport: Transport) -> None:
        _check_legacy_owner(owner_id)
        if type(transport) is not Transport or transport not in _TELEGRAM_TRANSPORTS:
            raise IdentityContractError("Invalid verified Telegram transport")
        object.__setattr__(self, "owner_id", owner_id)
        object.__setattr__(self, "transport", transport)

    def external_subject(self) -> VerifiedExternalSubject:
        reference = ExternalSubjectRef("telegram", str(self.owner_id))
        return VerifiedExternalSubject(reference, self.transport, _TRUSTED_ORIGIN)


def read_verified_telegram_owner(owner_id: int, *, transport: Transport) -> LegacyTelegramOwner:
    """Adapt only an owner already returned by successful V1 verification."""
    return LegacyTelegramOwner(owner_id, transport)


@dataclass(frozen=True, slots=True)
class AuthenticatedAccount:
    """Account context produced by a future trusted session verifier."""

    account: AccountRef
    session: AccountSessionRef
    transport: Transport
    scope: ClassVar[IdentityScope] = IdentityScope.ACCOUNT
    _origin: InitVar[object] = None

    def __post_init__(self, _origin: object) -> None:
        if (_origin is not _TRUSTED_ORIGIN or type(self.account) is not AccountRef
                or type(self.session) is not AccountSessionRef or type(self.transport) is not Transport):
            raise IdentityContractError("Expected trusted account session verification")

    @classmethod
    def from_trusted_session(
        cls, account: AccountRef, session: AccountSessionRef, transport: Transport
    ) -> "AuthenticatedAccount":
        """Only for a verifier that has already checked this session/account pair."""
        return cls(account, session, transport, _TRUSTED_ORIGIN)


@dataclass(frozen=True, slots=True)
class AnonymousSession:
    """Anonymous Web session context with no account identity."""

    session: AnonymousSessionRef
    transport: ClassVar[Transport] = Transport.WEB
    scope: ClassVar[IdentityScope] = IdentityScope.ANONYMOUS_SESSION

    def __post_init__(self) -> None:
        if type(self.session) is not AnonymousSessionRef:
            raise IdentityContractError("Expected anonymous session reference")


class BindingState(Enum):
    ACTIVE = "active"
    REVOKED = "revoked"


@dataclass(frozen=True, slots=True)
class SubjectBinding:
    """One row from a future authoritative mapping snapshot."""

    subject: ExternalSubjectRef
    account: AccountRef
    state: BindingState

    def __post_init__(self) -> None:
        if (type(self.subject) is not ExternalSubjectRef or type(self.account) is not AccountRef
                or type(self.state) is not BindingState):
            raise IdentityContractError("Invalid external binding fields")


def resolve_account_reference(
    verified: VerifiedExternalSubject, candidates: tuple[SubjectBinding, ...]
) -> AccountRef | None:
    """Evaluate a trusted complete snapshot. No lookup or authorization is performed."""
    if type(verified) is not VerifiedExternalSubject:
        raise IdentityContractError("Expected trusted external verification output")
    if type(candidates) is not tuple or len(candidates) != 1:
        return None
    binding = candidates[0]
    if (type(binding) is not SubjectBinding or binding.state is not BindingState.ACTIVE
            or binding.subject != verified.reference):
        return None
    return binding.account
