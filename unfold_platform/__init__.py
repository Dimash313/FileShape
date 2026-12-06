"""Isolated package composing the four platform foundation contracts."""

from typing import NamedTuple

from unfold_identity import (
    AnonymousSession,
    AuthenticatedAccount,
    IdentityContractError,
    IdentityScope,
    LegacyTelegramOwner,
    Transport,
    encode_reference,
)
from unfold_locale import Locale, resolve_locale
from unfold_policy import GrantSnapshot, PaidEligibility, evaluate_paid_eligibility
from unfold_registry import CapabilityUnavailable, V1HttpCapability, lookup_capability


SCHEMA_VERSION = 1
Principal = AnonymousSession | AuthenticatedAccount | LegacyTelegramOwner


class PlatformAssessment(NamedTuple):
    schema_version: int
    identity_scope: IdentityScope
    identity_transport: Transport
    display_locale: Locale
    physical_capability: V1HttpCapability | None
    paid_eligibility: PaidEligibility

    def __bool__(self) -> bool:
        raise TypeError("Inspect the individual platform assessment fields")


def _identity_context(principal: Principal) -> tuple[IdentityScope, Transport]:
    if type(principal) not in (AnonymousSession, AuthenticatedAccount, LegacyTelegramOwner):
        raise IdentityContractError("Expected an existing identity context")
    try:
        # AnonymousSession has a class-level transport, so also read its canonical session.
        if type(principal) is AnonymousSession:
            encode_reference(principal.session)
        return principal.scope, principal.transport
    except AttributeError:
        raise IdentityContractError("Incomplete identity context") from None


def assess_platform(
    principal: Principal, *, operation_id: str, input_family: str, output_format: str,
    capability_surface: str, execution_mode: str, now: int, snapshot: GrantSnapshot | None = None,
    route_locale: str | None = None, manual_locale: str | None = None,
    saved_locale: str | None = None, platform_locale: str | None = None,
    schema_version: int = SCHEMA_VERSION,
) -> PlatformAssessment:
    """Return separate identity, locale, physical and commercial observations."""
    if type(schema_version) is not int or schema_version != SCHEMA_VERSION:
        raise ValueError("Unsupported platform assessment schema version")
    locale = resolve_locale(route=route_locale, manual=manual_locale, saved=saved_locale, platform=platform_locale)
    scope, transport = _identity_context(principal)
    try:
        capability = lookup_capability(
            operation_id, input_family=input_family, output_format=output_format,
            surface=capability_surface, execution_mode=execution_mode,
        )
    except CapabilityUnavailable:
        capability = None

    paid = PaidEligibility.INVALID_EVIDENCE
    if type(principal) is AuthenticatedAccount:
        paid = evaluate_paid_eligibility(principal, snapshot, now=now)
    return PlatformAssessment(SCHEMA_VERSION, scope, transport, locale, capability, paid)
