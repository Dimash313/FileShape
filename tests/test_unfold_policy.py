"""Synthetic evidence for platform-scoped paid eligibility."""

import ast
import copy
from dataclasses import replace
from pathlib import Path
import pickle
from types import SimpleNamespace
import unittest

from unfold_identity import (
    AccountRef, AccountSessionRef, AnonymousSession, AnonymousSessionRef, AuthenticatedAccount,
    Transport, encode_reference, parse_reference, read_verified_telegram_owner,
)
from unfold_policy import (
    Grant, GrantOrigin, GrantSnapshot, GrantState, PaidEligibility, PaidScope, PolicyContractError,
    _TRUSTED_SOURCE, evaluate_paid_eligibility,
)
from unfold_registry import lookup_capability


REPO = Path(__file__).resolve().parents[1]
OWNER = AccountRef("00000000000040008000000000000001")
OTHER = AccountRef("00000000000040008000000000000002")
SESSION = AccountSessionRef("00000000000040008000000000000003")
MAX_TIME = (1 << 63) - 1


def principal(transport=Transport.WEB, *, owner=OWNER):
    return AuthenticatedAccount.from_trusted_session(owner, SESSION, transport)


def grant_fields(**changes):
    return dict(owner=OWNER, scope=PaidScope.WEB, origin=GrantOrigin.WEB_LEDGER,
                reference="synthetic-web-01", starts_at=20, ends_at=40, state=GrantState.ACTIVE) | changes


def snapshot_fields(*grants, **changes):
    return dict(owner=OWNER, grants=grants, observed_at=10, fresh_until=60) | changes


def evaluate(snapshot, transport=Transport.WEB, *, now=25):
    return evaluate_paid_eligibility(principal(transport), snapshot, now=now)


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.web = Grant(**grant_fields())
        self.telegram = Grant(**grant_fields(scope=PaidScope.TELEGRAM, origin=GrantOrigin.TELEGRAM_LEDGER,
                                            reference="synthetic-tg-01"))
        self.snapshot = GrantSnapshot.from_trusted_source(**snapshot_fields(self.web))

    def test_scope_matches_only_approved_transport_matrix(self):
        telegram = GrantSnapshot.from_trusted_source(**snapshot_fields(self.telegram))
        for snapshot, eligible in (
            (self.snapshot, (Transport.WEB,)),
            (telegram, (Transport.TELEGRAM_BOT, Transport.TELEGRAM_MINI_APP)),
        ):
            for transport in Transport:
                with self.subTest(snapshot=snapshot, transport=transport):
                    if transport in eligible:
                        expected = PaidEligibility.ELIGIBLE
                    elif transport in (Transport.ANDROID, Transport.IOS):
                        expected = PaidEligibility.UNSUPPORTED_TRANSPORT
                    else:
                        expected = PaidEligibility.NO_ELIGIBLE_GRANT
                    self.assertIs(evaluate(snapshot, transport), expected)

    def test_disjoint_scopes_coexist_without_inheriting_expiry_or_revocation(self):
        revoked = replace(self.telegram, state=GrantState.REVOKED)
        for rows in ((self.web, revoked), (revoked, self.web), (self.web, self.telegram)):
            snapshot = GrantSnapshot.from_trusted_source(**snapshot_fields(*rows))
            self.assertIs(evaluate(snapshot), PaidEligibility.ELIGIBLE)
            for transport in (Transport.TELEGRAM_BOT, Transport.TELEGRAM_MINI_APP):
                expected = PaidEligibility.ELIGIBLE if self.telegram in rows else PaidEligibility.NO_ELIGIBLE_GRANT
                self.assertIs(evaluate(snapshot, transport), expected)
            self.assertIs(evaluate(snapshot, now=40), PaidEligibility.NO_ELIGIBLE_GRANT)

    def test_snapshot_freshness_precedes_paid_validity_and_missing_is_not_empty(self):
        cases = {
            9: PaidEligibility.INVALID_EVIDENCE,
            10: PaidEligibility.NO_ELIGIBLE_GRANT,
            19: PaidEligibility.NO_ELIGIBLE_GRANT,
            20: PaidEligibility.ELIGIBLE,
            39: PaidEligibility.ELIGIBLE,
            40: PaidEligibility.NO_ELIGIBLE_GRANT,
            59: PaidEligibility.NO_ELIGIBLE_GRANT,
            60: PaidEligibility.INVALID_EVIDENCE,
        }
        for now, expected in cases.items():
            with self.subTest(now=now):
                self.assertIs(evaluate(self.snapshot, now=now), expected)
        self.assertIs(evaluate(None), PaidEligibility.INVALID_EVIDENCE)
        empty = GrantSnapshot.from_trusted_source(**snapshot_fields())
        self.assertIs(evaluate(empty), PaidEligibility.NO_ELIGIBLE_GRANT)
        for outcome in PaidEligibility:
            with self.subTest(outcome=outcome), self.assertRaises(TypeError):
                bool(outcome)

    def test_exact_owner_even_with_same_transport_and_session(self):
        self.assertIs(evaluate_paid_eligibility(principal(owner=OTHER), self.snapshot, now=25),
                      PaidEligibility.INVALID_EVIDENCE)
        equal_owner = AccountRef(OWNER.value)
        self.assertIs(evaluate_paid_eligibility(principal(owner=equal_owner), self.snapshot, now=25),
                      PaidEligibility.ELIGIBLE)
        foreign = replace(self.web, owner=OTHER)
        for rows in ((foreign,), (self.web, foreign), (foreign, self.web)):
            with self.subTest(rows=rows), self.assertRaises(PolicyContractError):
                GrantSnapshot.from_trusted_source(**snapshot_fields(*rows))

    def test_overlap_duplicates_and_conflicting_origins_fail_closed(self):
        linked_reference = replace(self.telegram, reference=self.web.reference)
        duplicate_ref = replace(self.web, starts_at=40, ends_at=50)
        overlap = replace(self.web, reference="different-ref", starts_at=39, ends_at=50)
        for other in (self.web, linked_reference, duplicate_ref, overlap, replace(overlap, state=GrantState.REVOKED)):
            for rows in ((self.web, other), (other, self.web)):
                with self.subTest(rows=rows), self.assertRaises(PolicyContractError):
                    GrantSnapshot.from_trusted_source(**snapshot_fields(*rows))
        adjacent = replace(overlap, starts_at=40)
        accepted = GrantSnapshot.from_trusted_source(**snapshot_fields(adjacent, self.web))
        self.assertIs(evaluate(accepted, now=40), PaidEligibility.ELIGIBLE)
        self.assertIs(evaluate(accepted, now=50), PaidEligibility.NO_ELIGIBLE_GRANT)

    def test_grant_fields_require_exact_types_supported_origin_and_canonical_token(self):
        invalid = {
            "owner": (True, OWNER.value, SESSION, object.__new__(AccountRef)),
            "scope": ("web", "mobile", "universal", "business", "team", "api", None),
            "origin": ("web", GrantOrigin.TELEGRAM_LEDGER, None),
            "reference": ("", "a" * 65, "ABC", " x", "x@example.test", "х", "abc\n", True),
            "starts_at": (-1, True, 20.0, "20", 40),
            "ends_at": (20, MAX_TIME + 1, float("nan")),
            "state": ("active", True, None),
            "schema_version": (True, 0, 2, 1.0, "1"),
        }
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(PolicyContractError):
                    Grant(**grant_fields(**{field: value}))

    def test_snapshot_fields_and_explicit_now_are_strictly_bounded(self):
        invalid = {
            "grants": ([self.web], (True,), (object.__new__(Grant),), (self.web,) * 129),
            "owner": (SESSION, object.__new__(AccountRef)),
            "observed_at": (-1, True, 60), "fresh_until": (MAX_TIME + 1, "60", 60.0),
            "schema_version": (False, 2),
        }
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(PolicyContractError):
                    GrantSnapshot.from_trusted_source(**snapshot_fields(self.web, **{field: value}))
        for now in (-1, MAX_TIME + 1, float("inf"), "25", True, None):
            with self.subTest(now=now):
                self.assertIs(evaluate(self.snapshot, now=now), PaidEligibility.INVALID_EVIDENCE)
        grant = replace(self.web, starts_at=0, ends_at=MAX_TIME, reference="r" * 64)
        valid = GrantSnapshot.from_trusted_source(**snapshot_fields(grant, observed_at=0, fresh_until=MAX_TIME))
        self.assertIs(evaluate(valid, now=0), PaidEligibility.ELIGIBLE)
        self.assertIs(evaluate(valid, now=MAX_TIME - 1), PaidEligibility.ELIGIBLE)
        self.assertIs(evaluate(valid, now=MAX_TIME), PaidEligibility.INVALID_EVIDENCE)

    def test_identity_claims_registry_and_raw_grants_carry_no_authority(self):
        capability = lookup_capability("merge-pdf", input_family="pdf", output_format="pdf",
                                      surface="http", execution_mode="server")
        parsed = parse_reference(encode_reference(OWNER))
        anonymous = AnonymousSession(AnonymousSessionRef(SESSION.value))
        legacy = read_verified_telegram_owner(1, transport=Transport.TELEGRAM_MINI_APP)
        for candidate in (parsed, anonymous, legacy, legacy.external_subject(), capability, True,
                          SimpleNamespace(account=OWNER, transport=Transport.WEB), object.__new__(AuthenticatedAccount)):
            with self.subTest(candidate=type(candidate).__name__):
                self.assertIs(evaluate_paid_eligibility(candidate, self.snapshot, now=25),
                              PaidEligibility.INVALID_EVIDENCE)
        for snapshot in (self.web, (self.web,), {"trusted": True, "grants": (self.web,)},
                         object.__new__(GrantSnapshot), capability):
            self.assertIs(evaluate(snapshot), PaidEligibility.INVALID_EVIDENCE)
        for source in (None, True, "trusted", object()):
            with self.subTest(source=source), self.assertRaises(PolicyContractError):
                GrantSnapshot(**snapshot_fields(self.web), _source=source)

    def test_ordinary_reinitialization_and_state_hooks_cannot_modify_carriers(self):
        accepted = {self.web: self.snapshot, self.snapshot: self.web}
        for carrier, valid, invalid in (
            (self.web, grant_fields(reference="replacement"), grant_fields(starts_at=-1)),
            (self.snapshot, snapshot_fields(self.web, fresh_until=80, _source=_TRUSTED_SOURCE),
             snapshot_fields(self.web, fresh_until=20)),
        ):
            before = hash(carrier)
            for args in (valid, invalid):
                with self.subTest(carrier=type(carrier).__name__), self.assertRaises(PolicyContractError):
                    carrier.__init__(**args)
            with self.assertRaises(AttributeError):
                carrier.owner = OTHER
            with self.assertRaises(TypeError):
                carrier.__setstate__(valid)
            self.assertEqual(hash(carrier), before)
            self.assertIn(carrier, accepted)
        self.assertEqual(self.web.reference, "synthetic-web-01")
        self.assertEqual(self.snapshot.fresh_until, 60)
        self.assertIs(evaluate(self.snapshot), PaidEligibility.ELIGIBLE)

    def test_failed_first_initialization_and_representation_preserve_privacy(self):
        invalid_ref = "synthetic-secret-fixture@example.test"
        for kind, fields in (
            (Grant, grant_fields(reference=invalid_ref)),
            (GrantSnapshot, snapshot_fields(self.web, observed_at=60, _source=_TRUSTED_SOURCE)),
        ):
            value = object.__new__(kind)
            with self.assertRaises(PolicyContractError) as error:
                value.__init__(**fields)
            self.assertFalse(hasattr(value, "owner"))
            self.assertNotIn(invalid_ref, str(error.exception))
            self.assertNotIn(OWNER.value, str(error.exception))
        for value in (self.web, self.snapshot):
            self.assertEqual(repr(value), f"{type(value).__name__}()")
            self.assertEqual(str(value), repr(value))
            for operation in (copy.copy, copy.deepcopy, pickle.dumps):
                with self.subTest(operation=operation.__name__), self.assertRaises(TypeError):
                    operation(value)

    def test_imports_stay_out_of_existing_runtime(self):
        tree = ast.parse((REPO / "unfold_policy.py").read_text(encoding="utf-8"))
        allowed = {"dataclasses", "enum", "re", "unfold_identity"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertTrue(all(module.name in allowed for module in node.names))
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0)
                self.assertIn(node.module, allowed)
        files = list(REPO.glob("*.py")) + [REPO / ".dockerignore", REPO / "Dockerfile"]
        for directory in ("api", "services", "miniapp/src"):
            files.extend(path for path in (REPO / directory).rglob("*")
                         if path.suffix in {".py", ".ts", ".tsx", ".js", ".mjs", ".html"})
        files.extend((REPO / "miniapp").glob("*.html"))
        for path in files:
            if path.name != "unfold_policy.py":
                self.assertNotRegex(path.read_text(encoding="utf-8"), r"\bunfold_policy\b|\bUnfoldPolicy\b", str(path))
