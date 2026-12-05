"""Isolated evaluation of platform-scoped paid eligibility."""

from dataclasses import dataclass
from enum import Enum
import re

from unfold_identity import (
    AccountRef,
    AccountSessionRef,
    AuthenticatedAccount,
    IdentityContractError,
    Transport,
    encode_reference,
)


SCHEMA_VERSION = 1
_MAX_TIME = (1 << 63) - 1
_MAX_SNAPSHOT_ROWS = 128
_REFERENCE = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
_TRUSTED_SOURCE = object()


class PolicyContractError(ValueError):
    """Malformed policy metadata or evidence."""


class PaidScope(Enum):
    WEB = "web"
    TELEGRAM = "telegram"


class GrantOrigin(Enum):
    WEB_LEDGER = PaidScope.WEB
    TELEGRAM_LEDGER = PaidScope.TELEGRAM


class GrantState(Enum):
    ACTIVE = "active"
    REVOKED = "revoked"


class PaidEligibility(Enum):
    ELIGIBLE = "eligible"
    NO_ELIGIBLE_GRANT = "no-eligible-grant"
    INVALID_EVIDENCE = "invalid-evidence"
    UNSUPPORTED_TRANSPORT = "unsupported-transport"

    def __bool__(self) -> bool:
        raise TypeError("Compare an explicit paid eligibility outcome")


def _valid_time(value: object) -> bool:
    return type(value) is int and 0 <= value <= _MAX_TIME


def _check_version_interval(version: int, start: int, end: int) -> None:
    if type(version) is not int or version != SCHEMA_VERSION:
        raise PolicyContractError("Unsupported policy schema version")
    if not _valid_time(start) or not _valid_time(end) or start >= end:
        raise PolicyContractError("Invalid policy time interval")


def _check_reference(value: object, expected_type: type) -> None:
    if type(value) is not expected_type:
        raise PolicyContractError("Wrong identity reference type")
    try:
        encode_reference(value)
    except IdentityContractError:
        raise PolicyContractError("Invalid identity reference") from None


class _PrivateValue:
    __slots__ = ()

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"

    def __reduce_ex__(self, protocol: int) -> object:
        raise TypeError("Policy values cannot be serialized")

    def __getstate__(self) -> object:
        raise TypeError("Policy state cannot be exported")

    def __setstate__(self, state: object) -> None:
        raise TypeError("Policy state cannot be restored")


@dataclass(frozen=True, init=False, repr=False)
class Grant(_PrivateValue):
    """Grant metadata. Authority comes from the trusted snapshot boundary."""

    __slots__ = ("owner", "scope", "origin", "reference", "starts_at", "ends_at", "state", "schema_version")
    owner: AccountRef
    scope: PaidScope
    origin: GrantOrigin
    reference: str
    starts_at: int
    ends_at: int
    state: GrantState
    schema_version: int

    def __init__(
        self, *, owner: AccountRef, scope: PaidScope, origin: GrantOrigin, reference: str,
        starts_at: int, ends_at: int, state: GrantState, schema_version: int = SCHEMA_VERSION,
    ) -> None:
        if hasattr(self, "owner"):
            raise PolicyContractError("Grant is already initialized")
        _check_reference(owner, AccountRef)
        _check_version_interval(schema_version, starts_at, ends_at)
        if type(scope) is not PaidScope or type(state) is not GrantState:
            raise PolicyContractError("Invalid paid scope or grant state")
        if type(origin) is not GrantOrigin or origin.value is not scope:
            raise PolicyContractError("Invalid origin for the paid scope")
        if type(reference) is not str or len(reference) > 64 or _REFERENCE.fullmatch(reference) is None:
            raise PolicyContractError("Invalid grant reference")

        object.__setattr__(self, "owner", owner)
        object.__setattr__(self, "scope", scope)
        object.__setattr__(self, "origin", origin)
        object.__setattr__(self, "reference", reference)
        object.__setattr__(self, "starts_at", starts_at)
        object.__setattr__(self, "ends_at", ends_at)
        object.__setattr__(self, "state", state)
        object.__setattr__(self, "schema_version", schema_version)


def _check_grants(owner: AccountRef, grants: tuple[Grant, ...]) -> None:
    if type(grants) is not tuple or len(grants) > _MAX_SNAPSHOT_ROWS:
        raise PolicyContractError("Invalid snapshot rows")
    references: set[str] = set()
    intervals: dict[PaidScope, list[tuple[int, int]]] = {scope: [] for scope in PaidScope}
    for grant in grants:
        if type(grant) is not Grant or not hasattr(grant, "schema_version") or grant.owner != owner:
            raise PolicyContractError("Invalid or foreign grant")
        if grant.reference in references:
            raise PolicyContractError("Repeated or conflicting grant reference")
        references.add(grant.reference)
        intervals[grant.scope].append((grant.starts_at, grant.ends_at))
    for scope_intervals in intervals.values():
        scope_intervals.sort()
        if any(end > next_start for (_, end), (next_start, _) in zip(scope_intervals, scope_intervals[1:])):
            raise PolicyContractError("Overlapping grants in one paid scope")


@dataclass(frozen=True, init=False, repr=False)
class GrantSnapshot(_PrivateValue):
    """An owner-scoped view supplied by authoritative trusted code."""

    __slots__ = ("owner", "grants", "observed_at", "fresh_until", "schema_version")
    owner: AccountRef
    grants: tuple[Grant, ...]
    observed_at: int
    fresh_until: int
    schema_version: int

    def __init__(
        self, *, owner: AccountRef, grants: tuple[Grant, ...], observed_at: int, fresh_until: int,
        schema_version: int = SCHEMA_VERSION, _source: object = None,
    ) -> None:
        if hasattr(self, "owner"):
            raise PolicyContractError("Snapshot is already initialized")
        if _source is not _TRUSTED_SOURCE:
            raise PolicyContractError("Expected a trusted authoritative snapshot")
        _check_reference(owner, AccountRef)
        _check_version_interval(schema_version, observed_at, fresh_until)
        _check_grants(owner, grants)

        object.__setattr__(self, "owner", owner)
        object.__setattr__(self, "grants", grants)
        object.__setattr__(self, "observed_at", observed_at)
        object.__setattr__(self, "fresh_until", fresh_until)
        object.__setattr__(self, "schema_version", schema_version)

    @classmethod
    def from_trusted_source(
        cls, *, owner: AccountRef, grants: tuple[Grant, ...], observed_at: int, fresh_until: int,
        schema_version: int = SCHEMA_VERSION,
    ) -> "GrantSnapshot":
        """Only for an authority that has already verified completeness and provenance."""
        return cls(owner=owner, grants=grants, observed_at=observed_at, fresh_until=fresh_until,
                   schema_version=schema_version, _source=_TRUSTED_SOURCE)


def evaluate_paid_eligibility(
    principal: AuthenticatedAccount, snapshot: GrantSnapshot | None, *, now: int,
) -> PaidEligibility:
    """Evaluate paid metadata for one verified principal and explicit instant."""
    if type(principal) is not AuthenticatedAccount or type(snapshot) is not GrantSnapshot or not _valid_time(now):
        return PaidEligibility.INVALID_EVIDENCE
    try:
        account, transport = principal.account, principal.transport
        _check_reference(account, AccountRef)
        _check_reference(principal.session, AccountSessionRef)
        if type(transport) is not Transport or snapshot.owner != account:
            return PaidEligibility.INVALID_EVIDENCE
        if not snapshot.observed_at <= now < snapshot.fresh_until:
            return PaidEligibility.INVALID_EVIDENCE
        grants = snapshot.grants
    except (AttributeError, PolicyContractError):
        return PaidEligibility.INVALID_EVIDENCE

    if transport is Transport.WEB:
        scope = PaidScope.WEB
    elif transport in (Transport.TELEGRAM_BOT, Transport.TELEGRAM_MINI_APP):
        scope = PaidScope.TELEGRAM
    else:
        return PaidEligibility.UNSUPPORTED_TRANSPORT
    if any(grant.scope is scope and grant.state is GrantState.ACTIVE and grant.starts_at <= now < grant.ends_at
           for grant in grants):
        return PaidEligibility.ELIGIBLE
    return PaidEligibility.NO_ELIGIBLE_GRANT
