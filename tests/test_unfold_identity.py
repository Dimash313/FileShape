"""Synthetic evidence for the isolated UnfoldIdentity v1 contracts."""

import ast
from contextlib import closing
import copy
from dataclasses import asdict
import hashlib
import hmac
import json
from pathlib import Path
import pickle
import re
import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import urlencode
from uuid import UUID

from api.auth import verify_init_data
from api.internal_access import ReplayGuard, sign_access_request
from unfold_identity import (
    AccountRef,
    AccountSessionRef,
    AnonymousSession,
    AnonymousSessionRef,
    AuthenticatedAccount,
    BindingState,
    ExternalSubjectRef,
    IdentityContractError,
    IdentityScope,
    LegacyOwnerOutOfRange,
    LegacyTelegramOwner,
    SubjectBinding,
    Transport,
    VerifiedExternalSubject,
    allocate_account_reference,
    encode_reference,
    parse_reference,
    read_verified_telegram_owner,
    resolve_account_reference,
)


OPAQUE_ID = "00000000000040008000000000000001"
OTHER_ID = "00000000000040008000000000000002"
MAX_SQLITE_OWNER = (1 << 63) - 1
REPO = Path(__file__).resolve().parents[1]


class IntegerSubclass(int):
    pass


class StringSubclass(str):
    pass


def synthetic_init_data(owner: int, issued_at: int, key: str) -> str:
    values = {"auth_date": str(issued_at), "user": json.dumps({"id": owner})}
    body = "\n".join(f"{k}={values[k]}" for k in sorted(values))
    secret = hmac.digest(b"WebAppData", key.encode(), hashlib.sha256)
    values["hash"] = hmac.new(secret, body.encode(), hashlib.sha256).hexdigest()
    return urlencode(values)


class ReferenceTests(unittest.TestCase):
    def test_canonical_wire_round_trip_for_each_reference_kind(self):
        for kind, reference_type in (
            ("account", AccountRef),
            ("account-session", AccountSessionRef),
            ("anonymous-session", AnonymousSessionRef),
        ):
            with self.subTest(kind=kind):
                wire = f"unfold-id:v1:{kind}:{OPAQUE_ID}"
                reference = parse_reference(wire)
                self.assertIs(type(reference), reference_type)
                self.assertEqual(reference, reference_type(OPAQUE_ID))
                self.assertEqual(encode_reference(reference), wire)

    def test_same_value_does_not_equate_account_and_session_domains(self):
        refs = [AccountRef(OPAQUE_ID), AccountSessionRef(OPAQUE_ID), AnonymousSessionRef(OPAQUE_ID)]
        self.assertEqual(len(set(refs)), 3)
        self.assertEqual(len({encode_reference(ref) for ref in refs}), 3)
        self.assertNotEqual(AccountRef(OPAQUE_ID), AccountRef(OTHER_ID))

    def test_reference_parser_rejects_alternate_versions_and_malformed_envelopes(self):
        prefix = "unfold-id:v1:account:"
        for label, invalid in {
            "version": f"unfold-id:v2:account:{OPAQUE_ID}",
            "noncanonical version": f"unfold-id:v01:account:{OPAQUE_ID}",
            "unknown kind": f"unfold-id:v1:telegram:{OPAQUE_ID}",
            "unknown prefix": f"other:v1:account:{OPAQUE_ID}",
            "legacy owner": prefix + "1",
            "space": " " + prefix + OPAQUE_ID,
            "trailing newline": prefix + OPAQUE_ID + "\n",
            "extra field": prefix + OPAQUE_ID + ":",
            "unicode": prefix + "１" * 32,
            "too long": prefix + OPAQUE_ID * 32,
            "bytes": (prefix + OPAQUE_ID).encode(),
            "object": {"reference": prefix + OPAQUE_ID},
            "bool": True,
            "nonfinite": float("nan"),
            "string subtype": StringSubclass(prefix + OPAQUE_ID),
        }.items():
            with self.subTest(label=label), self.assertRaises(IdentityContractError):
                parse_reference(invalid)

    def test_references_reject_noncanonical_ids_even_without_parsing(self):
        bad = [None, True, 1, OPAQUE_ID[:31], "A" + OPAQUE_ID[1:],
               OPAQUE_ID[:12] + "5" + OPAQUE_ID[13:], OPAQUE_ID[:16] + "7" + OPAQUE_ID[17:]]
        for value in bad:
            with self.subTest(value=value), self.assertRaises(IdentityContractError):
                AccountRef(value)

    def test_trusted_allocation_is_separate_from_reference_decoding(self):
        with patch("unfold_identity.uuid4", return_value=UUID(hex=OPAQUE_ID)) as mint:
            allocated = allocate_account_reference()
            mint.assert_called_once_with()
            self.assertEqual(allocated, AccountRef(OPAQUE_ID))
        with patch("unfold_identity.uuid4", side_effect=AssertionError("Parser ran allocator")):
            self.assertEqual(parse_reference(encode_reference(allocated)), allocated)


class LegacyTelegramTests(unittest.TestCase):
    def test_exact_int64_owner_round_trip_in_memory_on_both_telegram_surfaces(self):
        with closing(sqlite3.connect(":memory:")) as db:
            for owner in (1, (1 << 53) - 1, 1 << 53, MAX_SQLITE_OWNER):
                bot = read_verified_telegram_owner(owner, transport=Transport.TELEGRAM_BOT)
                mini = read_verified_telegram_owner(owner, transport=Transport.TELEGRAM_MINI_APP)
                with self.subTest(owner=owner):
                    self.assertIs(type(bot.owner_id), int)
                    self.assertEqual(db.execute("SELECT ?", (bot.owner_id,)).fetchone(), (owner,))
                    self.assertEqual(mini.owner_id, owner)
                    self.assertEqual(bot.external_subject().reference, mini.external_subject().reference)
                    self.assertNotEqual(bot.external_subject().transport, mini.external_subject().transport)
                    self.assertEqual(mini.external_subject().reference.subject, str(owner))
                    self.assertIs(bot.scope, IdentityScope.LEGACY_TELEGRAM_OWNER)
            self.assertNotEqual(
                read_verified_telegram_owner(1, transport=Transport.TELEGRAM_BOT).external_subject().reference,
                read_verified_telegram_owner(2, transport=Transport.TELEGRAM_BOT).external_subject().reference,
            )

    def test_adapter_rejects_unrepresentable_and_noninteger_owners(self):
        for owner in (0, -1, True, False, 1.0, float("inf"), float("nan"), "1", b"1",
                      None, {"id": 1}, IntegerSubclass(1)):
            with self.subTest(owner=owner), self.assertRaises(IdentityContractError):
                read_verified_telegram_owner(owner, transport=Transport.TELEGRAM_BOT)
        for owner in (1 << 63, 1 << 256):
            with self.subTest(owner=owner), self.assertRaises(LegacyOwnerOutOfRange):
                read_verified_telegram_owner(owner, transport=Transport.TELEGRAM_MINI_APP)

    def test_v1_signed_mini_app_limit_mismatch_is_explicit(self):
        owner = 1 << 63
        now = 1_800_000_000
        fixture_key = "synthetic-contract-fixture"
        verified = verify_init_data(synthetic_init_data(owner, now, fixture_key), fixture_key, now=now)
        self.assertEqual(verified, owner)
        with self.assertRaises(LegacyOwnerOutOfRange):
            read_verified_telegram_owner(verified, transport=Transport.TELEGRAM_MINI_APP)
        with closing(sqlite3.connect(":memory:")) as db, self.assertRaises(OverflowError):
            db.execute("SELECT ?", (verified,))

    def test_existing_signed_bot_bridge_preserves_maximum_owner(self):
        key, now = "synthetic-contract-fixture", 1_800_000_000
        nonce, scope = "a" * 32, "usage"
        signature = sign_access_request(key, MAX_SQLITE_OWNER, now, nonce, scope=scope)
        owner = ReplayGuard().verify(
            token=key, user=str(MAX_SQLITE_OWNER), timestamp=str(now),
            nonce=nonce, signature=signature, now=now, scope=scope,
        )
        self.assertEqual(
            read_verified_telegram_owner(owner, transport=Transport.TELEGRAM_BOT).owner_id,
            MAX_SQLITE_OWNER,
        )
        with self.assertRaises(ValueError):
            sign_access_request(key, MAX_SQLITE_OWNER + 1, now, nonce, scope=scope)

    def test_legacy_adapter_rejects_other_surfaces_and_string_aliases(self):
        for transport in (Transport.WEB, Transport.ANDROID, Transport.IOS, "telegram-bot", None):
            with self.subTest(transport=transport), self.assertRaises(IdentityContractError):
                read_verified_telegram_owner(1, transport=transport)

    def test_telegram_key_requires_a_canonical_durable_integer(self):
        for subject in ("0", "01", "-1", "+1", "1.0", "１", str(1 << 63)):
            with self.subTest(subject=subject), self.assertRaises(IdentityContractError):
                ExternalSubjectRef("telegram", subject)


class PrincipalAndBindingTests(unittest.TestCase):
    def setUp(self):
        self.account = AccountRef(OPAQUE_ID)
        self.key = ExternalSubjectRef("issuer-a", "sample-subject-123456")
        self.verified = VerifiedExternalSubject.from_trusted_verifier(self.key, Transport.WEB)
        self.binding = SubjectBinding(self.key, self.account, BindingState.ACTIVE)

    def test_scope_transport_and_principal_types_are_distinct(self):
        session = AccountSessionRef(OPAQUE_ID)
        anon = AnonymousSession(AnonymousSessionRef(OPAQUE_ID))
        for transport in Transport:
            with self.subTest(transport=transport):
                account_context = AuthenticatedAccount.from_trusted_session(self.account, session, transport)
                self.assertIs(account_context.transport, transport)
                self.assertIs(account_context.scope, IdentityScope.ACCOUNT)
                self.assertNotEqual(account_context, anon)
        self.assertIs(anon.scope, IdentityScope.ANONYMOUS_SESSION)
        self.assertIs(anon.transport, Transport.WEB)
        self.assertFalse(hasattr(anon, "account"))
        self.assertFalse(hasattr(self.verified, "account"))
        with self.assertRaises(IdentityContractError):
            AuthenticatedAccount.from_trusted_session(self.account, anon.session, Transport.WEB)
        with self.assertRaises(IdentityContractError):
            AnonymousSession(session)

    def test_parsing_and_constructing_raw_subjects_never_create_trusted_context(self):
        account = parse_reference(encode_reference(self.account))
        session = parse_reference(encode_reference(AccountSessionRef(OPAQUE_ID)))
        with self.assertRaises(IdentityContractError):
            AuthenticatedAccount(account, session, Transport.WEB)
        with self.assertRaises(IdentityContractError):
            VerifiedExternalSubject(self.key, Transport.WEB, object())
        with self.assertRaises(IdentityContractError):
            resolve_account_reference(self.key, (self.binding,))
        with self.assertRaises(IdentityContractError):
            resolve_account_reference(SimpleNamespace(reference=self.key, verified=True), (self.binding,))
        with self.assertRaises(IdentityContractError):
            resolve_account_reference({"namespace": self.key.namespace, "verified": True}, (self.binding,))

    def test_future_verified_boundary_is_distinct_from_legacy_telegram(self):
        for transport in (Transport.WEB, Transport.ANDROID, Transport.IOS):
            self.assertIs(VerifiedExternalSubject.from_trusted_verifier(self.key, transport).transport, transport)
        with self.assertRaises(IdentityContractError):
            VerifiedExternalSubject.from_trusted_verifier(
                ExternalSubjectRef("telegram", "1"), Transport.WEB
            )
        with self.assertRaises(IdentityContractError):
            VerifiedExternalSubject.from_trusted_verifier(self.key, Transport.TELEGRAM_BOT)

    def test_provider_namespaces_and_subject_case_are_not_aliased(self):
        same_place = ExternalSubjectRef("issuer-a", self.key.subject)
        other_place = ExternalSubjectRef("issuer-b", self.key.subject)
        other_case = ExternalSubjectRef("issuer-a", self.key.subject.upper())
        self.assertEqual(same_place, self.key)
        self.assertEqual(len({same_place, other_place, other_case}), 3)
        self.assertNotEqual(ExternalSubjectRef("telegram", "1"), ExternalSubjectRef("issuer-a", "1"))
        for foreign in (other_place, other_case):
            self.assertIsNone(resolve_account_reference(
                self.verified, (SubjectBinding(foreign, self.account, BindingState.ACTIVE),)
            ))

    def test_external_fields_are_bounded_and_exact_type(self):
        for namespace, subject in (
            ("a" * 32, "x" * 128), ("issuer-2", "abc_123-DEF"),
        ):
            self.assertEqual(ExternalSubjectRef(namespace, subject).subject, subject)
        for namespace, subject in (
            ("x" * 33, "valid"), ("Issuer", "valid"), ("a/b", "valid"), ("x", "x" * 129),
            ("x", ""), ("x", "name@example.test"), ("x", "ab cd"), ("x", "x\n"),
            ("x", True), ("x", 1), (True, "x"), ("x", StringSubclass("good")),
        ):
            with self.subTest(namespace=namespace, subject=subject), self.assertRaises(IdentityContractError):
                ExternalSubjectRef(namespace, subject)

    def test_only_one_active_exact_match_returns_reference(self):
        result = resolve_account_reference(self.verified, (self.binding,))
        self.assertIs(result, self.account)
        self.assertIs(type(result), AccountRef)
        self.assertEqual(self.binding.state, BindingState.ACTIVE)
        self.assertIs(self.binding.subject, self.key)
        with self.assertRaises(AttributeError):
            self.binding.state = BindingState.REVOKED
        with self.assertRaises(AttributeError):
            self.key.subject = "replacement"

    def test_resolution_fails_closed_on_missing_duplicate_conflicting_and_revoked_rows(self):
        revoked = SubjectBinding(self.key, self.account, BindingState.REVOKED)
        conflict = SubjectBinding(self.key, AccountRef(OTHER_ID), BindingState.ACTIVE)
        another_owner = SubjectBinding(
            ExternalSubjectRef("issuer-a", "other-owner"), self.account, BindingState.ACTIVE
        )
        for label, rows in {
            "missing": (), "revoked": (revoked,), "duplicate": (self.binding, self.binding),
            "ambiguous": (self.binding, conflict), "conflicting status": (self.binding, revoked),
            "foreign": (another_owner,), "mixed owners": (self.binding, another_owner),
            "unknown": None, "invalid state": ({"state": "active"},), "list": [self.binding],
        }.items():
            with self.subTest(label=label):
                self.assertIsNone(resolve_account_reference(self.verified, rows))

    def test_binding_requires_real_types_and_never_grants_permissions(self):
        for key, account, state in (
            (self.verified, self.account, BindingState.ACTIVE),
            (self.key, AnonymousSessionRef(OPAQUE_ID), BindingState.ACTIVE),
            (self.key, self.account, "active"),
        ):
            with self.subTest(state=state), self.assertRaises(IdentityContractError):
                SubjectBinding(key, account, state)
        with self.assertRaises(IdentityContractError):
            encode_reference(self.binding)

    def test_private_values_are_redacted_and_outside_the_wire_contract(self):
        owner = read_verified_telegram_owner(9876543210, transport=Transport.TELEGRAM_BOT)
        for value in (self.key, self.verified, self.binding, owner, owner.external_subject()):
            with self.subTest(kind=type(value).__name__):
                self.assertNotIn(self.key.subject, repr(value))
                self.assertNotIn(str(owner.owner_id), repr(value))
                self.assertNotIn(self.account.value, repr(value))
                with self.assertRaises(IdentityContractError) as error:
                    encode_reference(value)
                self.assertNotIn(self.key.subject, str(error.exception))
                with self.assertRaises(TypeError):
                    pickle.dumps(value)
                with self.assertRaises(TypeError):
                    json.dumps(value)
        for record in (self.verified, self.binding):
            with self.assertRaises(TypeError):
                asdict(record)
        self.assertNotIn(self.account.value, repr(self.account))


class InitializationIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.account = AccountRef(OPAQUE_ID)
        self.session = AccountSessionRef(OPAQUE_ID)
        self.subject = ExternalSubjectRef("issuer-a", "synthetic-a")
        self.other = ExternalSubjectRef("issuer-b", "synthetic-b")
        self.verified = VerifiedExternalSubject.from_trusted_verifier(self.subject, Transport.WEB)
        self.match = SubjectBinding(self.subject, self.account, BindingState.ACTIVE)
        self.foreign = SubjectBinding(self.other, AccountRef(OTHER_ID), BindingState.ACTIVE)

    def test_verified_subject_alias_cannot_redirect_resolution(self):
        keys = {self.subject: self.match}
        before = hash(self.subject)
        self.assertIsNone(resolve_account_reference(self.verified, (self.foreign,)))
        for namespace, subject in (("issuer-b", "synthetic-b"), ("issuer-a", "bad subject")):
            with self.subTest(namespace=namespace, subject=subject):
                with self.assertRaises(IdentityContractError):
                    self.subject.__init__(namespace, subject)
                self.assertIs(self.verified.reference, self.subject)
                self.assertEqual(hash(self.subject), before)
                self.assertIs(keys[ExternalSubjectRef("issuer-a", "synthetic-a")], self.match)
                self.assertIsNone(resolve_account_reference(self.verified, (self.foreign,)))
                self.assertIs(resolve_account_reference(self.verified, (self.match,)), self.account)

    def test_failed_verified_provenance_cannot_rewrite_assertion(self):
        assertions = {self.verified}
        for origin in (None, object()):
            with self.subTest(origin=origin), self.assertRaises(IdentityContractError):
                self.verified.__init__(self.other, Transport.IOS, origin)
        self.assertIs(self.verified.reference, self.subject)
        self.assertIs(self.verified.transport, Transport.WEB)
        self.assertIn(VerifiedExternalSubject.from_trusted_verifier(self.subject, Transport.WEB), assertions)
        self.assertIsNone(resolve_account_reference(self.verified, (self.foreign,)))
        self.assertIs(resolve_account_reference(self.verified, (self.match,)), self.account)

    def test_reinitialization_rejects_even_valid_trusted_inputs(self):
        with patch.object(VerifiedExternalSubject, "__init__", autospec=True,
                          side_effect=VerifiedExternalSubject.__init__) as initializer:
            replacement = VerifiedExternalSubject.from_trusted_verifier(self.other, Transport.IOS)
            verified_args = initializer.call_args.args[1:]
        self.assertIs(replacement.reference, self.other)
        with self.assertRaises(IdentityContractError):
            self.verified.__init__(*verified_args)
        self.assertIs(self.verified.reference, self.subject)
        self.assertIs(self.verified.transport, Transport.WEB)
        self.assertIsNone(resolve_account_reference(self.verified, (self.foreign,)))

        context = AuthenticatedAccount.from_trusted_session(self.account, self.session, Transport.WEB)
        with patch.object(AuthenticatedAccount, "__init__", autospec=True,
                          side_effect=AuthenticatedAccount.__init__) as initializer:
            replacement = AuthenticatedAccount.from_trusted_session(
                AccountRef(OTHER_ID), AccountSessionRef(OTHER_ID), Transport.IOS
            )
            account_args = initializer.call_args.args[1:]
        self.assertEqual(replacement.account, AccountRef(OTHER_ID))
        with self.assertRaises(IdentityContractError):
            context.__init__(*account_args)
        self.assertIs(context.account, self.account)
        self.assertIs(context.session, self.session)
        self.assertIs(context.transport, Transport.WEB)

    def test_legacy_owner_and_telegram_assertion_keep_owner_and_lane(self):
        owner = read_verified_telegram_owner(MAX_SQLITE_OWNER, transport=Transport.TELEGRAM_BOT)
        verified = owner.external_subject()
        owners = {owner}
        for owner_id, transport in ((1, Transport.TELEGRAM_MINI_APP), (True, Transport.WEB)):
            with self.subTest(owner_id=owner_id, transport=transport), self.assertRaises(IdentityContractError):
                owner.__init__(owner_id, transport)
        self.assertEqual(owner.owner_id, MAX_SQLITE_OWNER)
        self.assertIs(owner.transport, Transport.TELEGRAM_BOT)
        self.assertEqual(owner.external_subject(), verified)
        self.assertIn(owner, owners)
        with self.assertRaises(IdentityContractError):
            verified.reference.__init__("telegram", "1")
        self.assertEqual(verified.reference.subject, str(MAX_SQLITE_OWNER))
        self.assertIs(verified.transport, Transport.TELEGRAM_BOT)

    def test_every_reference_remains_canonical_and_hashable_after_reinitialization(self):
        for kind in (AccountRef, AccountSessionRef, AnonymousSessionRef):
            with self.subTest(kind=kind.__name__):
                reference = kind(OPAQUE_ID)
                original_wire = encode_reference(reference)
                keys = {reference}
                for replacement in (OTHER_ID, "noncanonical", StringSubclass(OPAQUE_ID)):
                    with self.subTest(replacement=replacement), self.assertRaises(IdentityContractError):
                        reference.__init__(replacement)
                self.assertEqual(encode_reference(reference), original_wire)
                self.assertIn(reference, keys)
                self.assertIn(kind(OPAQUE_ID), keys)

    def test_failed_reference_initialization_cannot_poison_encoder_or_existing_binding(self):
        with self.assertRaises(IdentityContractError):
            self.account.__init__("noncanonical")
        self.assertEqual(encode_reference(self.account), f"unfold-id:v1:account:{OPAQUE_ID}")
        self.assertIs(resolve_account_reference(self.verified, (self.match,)), self.account)

    def test_authenticated_context_cannot_replace_any_field(self):
        context = AuthenticatedAccount.from_trusted_session(self.account, self.session, Transport.WEB)
        contexts = {context}
        for account, session, transport in (
            (AccountRef(OTHER_ID), AccountSessionRef(OTHER_ID), Transport.IOS),
            (self.session, self.account, "web"),
        ):
            with self.subTest(transport=transport), self.assertRaises(IdentityContractError):
                context.__init__(account, session, transport)
        self.assertIs(context.account, self.account)
        self.assertIs(context.session, self.session)
        self.assertIs(context.transport, Transport.WEB)
        self.assertIn(AuthenticatedAccount.from_trusted_session(self.account, self.session, Transport.WEB), contexts)

    def test_anonymous_context_cannot_replace_its_session(self):
        session = AnonymousSessionRef(OPAQUE_ID)
        context = AnonymousSession(session)
        keys = {context}
        for replacement in (AnonymousSessionRef(OTHER_ID), self.session):
            with self.subTest(replacement=replacement), self.assertRaises(IdentityContractError):
                context.__init__(replacement)
        self.assertIs(context.session, session)
        self.assertIn(AnonymousSession(session), keys)
        self.assertIs(context.transport, Transport.WEB)
        self.assertIs(context.scope, IdentityScope.ANONYMOUS_SESSION)

    def test_binding_reinitialization_preserves_exact_fields_and_resolution(self):
        keys = {self.match}
        for subject, account, state in (
            (self.other, AccountRef(OTHER_ID), BindingState.REVOKED),
            (self.subject, self.session, BindingState.ACTIVE),
            (self.subject, self.account, "active"),
        ):
            with self.subTest(state=state), self.assertRaises(IdentityContractError):
                self.match.__init__(subject, account, state)
        self.assertIs(self.match.subject, self.subject)
        self.assertIs(self.match.account, self.account)
        self.assertIs(self.match.state, BindingState.ACTIVE)
        self.assertIn(SubjectBinding(self.subject, self.account, BindingState.ACTIVE), keys)
        self.assertIs(resolve_account_reference(self.verified, (self.match,)), self.account)

    def test_failed_first_initialization_publishes_no_fields(self):
        cases = (
            (AccountRef, ("bad",), ("value",)),
            (AccountSessionRef, (True,), ("value",)),
            (AnonymousSessionRef, (None,), ("value",)),
            (ExternalSubjectRef, ("issuer-a", "bad subject"), ("namespace", "subject")),
            (VerifiedExternalSubject, (self.subject, Transport.WEB), ("reference", "transport")),
            (LegacyTelegramOwner, (1, Transport.WEB), ("owner_id", "transport")),
            (AuthenticatedAccount, (self.account, self.session, Transport.WEB), ("account", "session", "transport")),
            (AnonymousSession, (self.session,), ("session",)),
            (SubjectBinding, (self.subject, self.session, BindingState.ACTIVE), ("subject", "account", "state")),
        )
        for kind, args, fields in cases:
            with self.subTest(kind=kind.__name__):
                # Retain an empty instance to inspect the effects of a rejected first initialization.
                value = object.__new__(kind)
                with self.assertRaises(IdentityContractError):
                    value.__init__(*args)
                for field in fields:
                    self.assertFalse(hasattr(value, field), field)

    def test_boundaries_reject_incomplete_instances_of_exact_types(self):
        for kind in (AccountRef, AccountSessionRef, AnonymousSessionRef):
            with self.subTest(kind=kind.__name__), self.assertRaises(IdentityContractError):
                encode_reference(object.__new__(kind))
        with self.assertRaises(IdentityContractError):
            VerifiedExternalSubject.from_trusted_verifier(object.__new__(ExternalSubjectRef), Transport.WEB)
        with self.assertRaises(IdentityContractError):
            resolve_account_reference(object.__new__(VerifiedExternalSubject), (self.match,))
        self.assertIsNone(resolve_account_reference(self.verified, (object.__new__(SubjectBinding),)))
        with self.assertRaises(IdentityContractError):
            SubjectBinding(self.subject, object.__new__(AccountRef), BindingState.ACTIVE)
        with self.assertRaises(IdentityContractError):
            AuthenticatedAccount.from_trusted_session(self.account, object.__new__(AccountSessionRef), Transport.WEB)
        with self.assertRaises(IdentityContractError):
            AnonymousSession(object.__new__(AnonymousSessionRef))
        with self.assertRaises(IdentityContractError):
            object.__new__(LegacyTelegramOwner).external_subject()

    def test_resolver_rejects_malformed_nested_fields_and_wrong_reference_kinds(self):
        # Inject incomplete or corrupt fixture records below the constructor to exercise boundary validation.
        bad_ref = object.__new__(AccountRef)
        object.__setattr__(bad_ref, "_fields", ("noncanonical",))
        bad_subject = object.__new__(ExternalSubjectRef)
        object.__setattr__(bad_subject, "_fields", ("telegram", "01"))
        with self.assertRaises(IdentityContractError):
            encode_reference(bad_ref)
        for fields in (
            (),
            (self.subject, self.account),
            (self.subject, self.account, "active"),
            (self.subject, self.session, BindingState.ACTIVE),
            (self.subject, AnonymousSessionRef(OPAQUE_ID), BindingState.ACTIVE),
            (self.subject, bad_ref, BindingState.ACTIVE),
            (self.subject, object.__new__(AccountRef), BindingState.ACTIVE),
            (self.verified, self.account, BindingState.ACTIVE),
            (object.__new__(ExternalSubjectRef), self.account, BindingState.ACTIVE),
            (bad_subject, self.account, BindingState.ACTIVE),
        ):
            with self.subTest(fields=fields):
                row = object.__new__(SubjectBinding)
                object.__setattr__(row, "_fields", fields)
                self.assertIsNone(resolve_account_reference(self.verified, (row,)))
        self.assertIs(resolve_account_reference(self.verified, (self.match,)), self.account)

    def test_resolver_checks_context_provenance_subject_and_lane_before_rows(self):
        # Retain the actual trusted marker in fault fixtures for the nested shape and lane checks.
        _, _, origin = self.verified._fields
        for fields in (
            (self.subject, Transport.WEB, object()),
            (self.subject, "web", origin),
            (self.subject, Transport.TELEGRAM_BOT, origin),
            (self.account, Transport.WEB, origin),
            (object.__new__(ExternalSubjectRef), Transport.WEB, origin),
            (ExternalSubjectRef("telegram", "1"), Transport.WEB, origin),
        ):
            with self.subTest(fields=fields):
                verified = object.__new__(VerifiedExternalSubject)
                object.__setattr__(verified, "_fields", fields)
                with self.assertRaises(IdentityContractError):
                    resolve_account_reference(verified, ())
        self.assertIs(resolve_account_reference(self.verified, (self.match,)), self.account)

    def test_only_opaque_wire_codec_is_supported_for_value_transfer(self):
        anonymous = AnonymousSessionRef(OPAQUE_ID)
        for value in (
            self.account, self.session, anonymous, self.subject, self.verified, self.match,
            read_verified_telegram_owner(1, transport=Transport.TELEGRAM_BOT),
            AuthenticatedAccount.from_trusted_session(self.account, self.session, Transport.WEB),
            AnonymousSession(anonymous),
        ):
            for operation in (copy.copy, copy.deepcopy, pickle.dumps, json.dumps, asdict):
                with self.subTest(kind=type(value).__name__, operation=operation.__name__):
                    with self.assertRaises(TypeError):
                        operation(value)
            self.assertNotIn(OPAQUE_ID, repr(value))
            self.assertNotIn(self.subject.subject, repr(value))

    def test_serialization_hooks_do_not_publish_or_replace_fields(self):
        for value, state in ((self.account, [OTHER_ID]), (self.verified, [self.other, Transport.IOS])):
            with self.subTest(kind=type(value).__name__):
                with self.assertRaises(TypeError):
                    value.__getstate__()
                with self.assertRaises(TypeError):
                    value.__setstate__(state)
        self.assertEqual(encode_reference(self.account), f"unfold-id:v1:account:{OPAQUE_ID}")
        self.assertIsNone(resolve_account_reference(self.verified, (self.foreign,)))


class DependencyBoundaryTests(unittest.TestCase):
    def test_foundation_imports_only_its_stdlib_dependencies(self):
        tree = ast.parse((REPO / "unfold_identity.py").read_text(encoding="utf-8"))
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(name.name for name in node.names)
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0)
                imports.add(node.module)
        self.assertLessEqual(imports, {"dataclasses", "enum", "re", "typing", "uuid"})

    def test_production_sources_have_no_identity_edges(self):
        marker = re.compile(r"\bunfold_identity\b|\bUnfoldIdentity\b|unfold-id:v1:")
        files = [REPO / "main.py", REPO / "config.py"]
        for directory in ("api", "services"):
            files.extend((REPO / directory).rglob("*.py"))
        files.extend((REPO / "miniapp").glob("*.html"))
        for extension in ("*.ts", "*.tsx", "*.js", "*.mjs"):
            files.extend((REPO / "miniapp" / "src").rglob(extension))
        self.assertTrue(files)
        for file in files:
            with self.subTest(path=file.relative_to(REPO)):
                self.assertNotRegex(file.read_text(encoding="utf-8"), marker)
