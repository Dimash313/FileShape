"""Synthetic composition and read-only V1 compatibility evidence."""

import ast
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import unittest

from api.capability_manifest import build_http_capabilities
from api.conversion_catalog import SUPPORTED, file_kind
from unfold_identity import (
    AccountRef, AccountSessionRef, AnonymousSession, AnonymousSessionRef, AuthenticatedAccount,
    IdentityContractError, IdentityScope, LegacyOwnerOutOfRange, LegacyTelegramOwner, Transport,
    encode_reference, parse_reference, read_verified_telegram_owner,
)
from unfold_locale import UnsupportedLocaleRoute
from unfold_platform import assess_platform
from unfold_policy import Grant, GrantOrigin, GrantSnapshot, GrantState, PaidEligibility, PaidScope, PolicyContractError
from unfold_registry import RegistryError, lookup_capability


REPO = Path(__file__).resolve().parents[1]
ACCOUNT = AccountRef("00000000000040008000000000000001")
FOREIGN = AccountRef("00000000000040008000000000000002")
SESSION = AccountSessionRef("00000000000040008000000000000003")
ANONYMOUS = AnonymousSession(AnonymousSessionRef(SESSION.value))
HTTP_PDF = dict(operation_id="merge-pdf", input_family="pdf", output_format="pdf",
                capability_surface="http", execution_mode="server")


def assessment(principal=ANONYMOUS, **overrides):
    return assess_platform(principal, **(HTTP_PDF | {"now": 25} | overrides))


def snapshot(*grants, owner=ACCOUNT):
    return GrantSnapshot.from_trusted_source(owner=owner, grants=grants, observed_at=10, fresh_until=60)


WEB_GRANT = Grant(owner=ACCOUNT, scope=PaidScope.WEB, origin=GrantOrigin.WEB_LEDGER, reference="fixture-web",
                  starts_at=20, ends_at=40, state=GrantState.ACTIVE)
TELEGRAM_GRANT = Grant(owner=ACCOUNT, scope=PaidScope.TELEGRAM, origin=GrantOrigin.TELEGRAM_LEDGER,
                       reference="fixture-tg", starts_at=20, ends_at=40, state=GrantState.ACTIVE)


class PlatformTests(unittest.TestCase):
    def test_locale_precedence_and_invalid_routes_survive_composition(self):
        context = AuthenticatedAccount.from_trusted_session(ACCOUNT, SESSION, Transport.WEB)
        grants = snapshot(WEB_GRANT)
        for locales, expected in (
            ({}, "en"), ({"platform_locale": "ru-RU"}, "ru"),
            ({"saved_locale": "ru", "platform_locale": "en-US"}, "ru"),
            ({"manual_locale": "en", "saved_locale": "ru", "platform_locale": "ru-RU"}, "en"),
            ({"route_locale": "ru", "manual_locale": "en", "saved_locale": "en"}, "ru"),
        ):
            with self.subTest(locales=locales):
                result = assessment(context, snapshot=grants, **locales)
                self.assertEqual(result.display_locale, expected)
                self.assertIs(result.identity_transport, Transport.WEB)
                self.assertIs(result.paid_eligibility, PaidEligibility.ELIGIBLE)
        for invalid in ("", "de", "ru-RU", True):
            with self.subTest(invalid=invalid), self.assertRaises(UnsupportedLocaleRoute):
                assessment(context, snapshot=grants, route_locale=invalid, saved_locale="ru")

    def test_paid_and_physical_outcomes_are_independent_across_transport_matrix(self):
        for transport in Transport:
            principal = AuthenticatedAccount.from_trusted_session(ACCOUNT, SESSION, transport)
            for grant in (WEB_GRANT, TELEGRAM_GRANT):
                for surface, mode in (("http", "server"), ("http", "local"), (transport.value, "server")):
                    with self.subTest(transport=transport, grant=grant.scope, surface=surface, mode=mode):
                        result = assessment(principal, snapshot=snapshot(grant),
                                            capability_surface=surface, execution_mode=mode)
                        self.assertIs(result.identity_scope, IdentityScope.ACCOUNT)
                        self.assertIs(result.identity_transport, transport)
                        if (surface, mode) == ("http", "server"):
                            self.assertEqual(result.physical_capability.surface, "http")
                            self.assertEqual(result.physical_capability.execution_mode, "server")
                        else:
                            self.assertIsNone(result.physical_capability)
                        if transport in (Transport.ANDROID, Transport.IOS):
                            expected = PaidEligibility.UNSUPPORTED_TRANSPORT
                        elif (grant.scope is PaidScope.WEB) == (transport is Transport.WEB):
                            expected = PaidEligibility.ELIGIBLE
                        else:
                            expected = PaidEligibility.NO_ELIGIBLE_GRANT
                        self.assertIs(result.paid_eligibility, expected)

    def test_missing_foreign_revoked_stale_and_conflicting_commercial_evidence(self):
        principal = AuthenticatedAccount.from_trusted_session(ACCOUNT, SESSION, Transport.WEB)
        revoked = replace(WEB_GRANT, state=GrantState.REVOKED)
        capability = lookup_capability("merge-pdf", input_family="pdf", output_format="pdf",
                                       surface="http", execution_mode="server")
        cases = (
            (snapshot(), 25, PaidEligibility.NO_ELIGIBLE_GRANT),
            (snapshot(revoked), 25, PaidEligibility.NO_ELIGIBLE_GRANT),
            (snapshot(WEB_GRANT, TELEGRAM_GRANT), 20, PaidEligibility.ELIGIBLE),
            (snapshot(WEB_GRANT), 19, PaidEligibility.NO_ELIGIBLE_GRANT),
            (snapshot(WEB_GRANT), 40, PaidEligibility.NO_ELIGIBLE_GRANT),
            (snapshot(WEB_GRANT), 9, PaidEligibility.INVALID_EVIDENCE),
            (snapshot(WEB_GRANT), 60, PaidEligibility.INVALID_EVIDENCE),
            (snapshot(WEB_GRANT), True, PaidEligibility.INVALID_EVIDENCE),
            (snapshot(replace(WEB_GRANT, owner=FOREIGN), owner=FOREIGN), 25, PaidEligibility.INVALID_EVIDENCE),
            (None, 25, PaidEligibility.INVALID_EVIDENCE),
            (True, 25, PaidEligibility.INVALID_EVIDENCE),
            (capability, 25, PaidEligibility.INVALID_EVIDENCE),
            ({"trusted": True, "grants": (WEB_GRANT,)}, 25, PaidEligibility.INVALID_EVIDENCE),
            (object.__new__(GrantSnapshot), 25, PaidEligibility.INVALID_EVIDENCE),
        )
        for evidence, now, expected in cases:
            with self.subTest(evidence=type(evidence).__name__, now=now, expected=expected):
                result = assessment(principal, snapshot=evidence, now=now)
                self.assertIs(result.paid_eligibility, expected)
                self.assertIs(result.physical_capability, capability)
        for rows in ((WEB_GRANT, WEB_GRANT), (WEB_GRANT, replace(revoked, reference="fixture-other"))):
            with self.subTest(rows=rows), self.assertRaises(PolicyContractError):
                snapshot(*rows)

    def test_anonymous_legacy_and_account_contexts_never_promote_each_other(self):
        grants = snapshot(WEB_GRANT, TELEGRAM_GRANT)
        anonymous = assessment(snapshot=grants, route_locale="ru")
        self.assertIs(anonymous.identity_scope, IdentityScope.ANONYMOUS_SESSION)
        self.assertIs(anonymous.identity_transport, Transport.WEB)
        self.assertIs(anonymous.paid_eligibility, PaidEligibility.INVALID_EVIDENCE)
        owner_id = (1 << 63) - 1
        for lane in (Transport.TELEGRAM_BOT, Transport.TELEGRAM_MINI_APP):
            legacy = read_verified_telegram_owner(owner_id, transport=lane)
            result = assessment(legacy, snapshot=grants)
            self.assertIs(result.identity_scope, IdentityScope.LEGACY_TELEGRAM_OWNER)
            self.assertIs(result.identity_transport, lane)
            self.assertIs(result.paid_eligibility, PaidEligibility.INVALID_EVIDENCE)
            self.assertEqual(legacy.owner_id, owner_id)
            self.assertEqual(legacy.external_subject().reference.namespace, "telegram")
            self.assertNotIn(str(owner_id), repr(result))
        with self.assertRaises(LegacyOwnerOutOfRange):
            read_verified_telegram_owner(owner_id + 1, transport=Transport.TELEGRAM_MINI_APP)
        self.assertNotEqual(ANONYMOUS.session, SESSION)

    def test_parsed_references_and_uninitialized_principals_are_rejected(self):
        wire = f"unfold-id:v1:account:{ACCOUNT.value}"
        reference = parse_reference(wire)
        self.assertEqual(encode_reference(reference), wire)
        legacy = read_verified_telegram_owner(1, transport=Transport.TELEGRAM_BOT)
        for value in (
            reference, SESSION, None, True, legacy.external_subject(),
            SimpleNamespace(account=ACCOUNT, session=SESSION, transport=Transport.WEB),
            object.__new__(AuthenticatedAccount), object.__new__(AnonymousSession), object.__new__(LegacyTelegramOwner),
        ):
            with self.subTest(value=type(value).__name__), self.assertRaises(IdentityContractError) as failure:
                assessment(value, snapshot=snapshot(WEB_GRANT))
            self.assertNotIn(ACCOUNT.value, str(failure.exception))
        with self.assertRaises(IdentityContractError):
            AuthenticatedAccount.from_trusted_session(ACCOUNT, ANONYMOUS.session, Transport.WEB)

    def test_version_and_registry_errors_fail_closed(self):
        for version in (True, "1", 0, 2):
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, "Unsupported platform"):
                assessment(schema_version=version)
        for fields in (
            {"operation_id": "zip-extract"}, {"operation_id": "pdf:merge"}, {"capability_surface": "HTTP"},
            {"execution_mode": "cloud"}, {"input_family": []}, {"output_format": ".pdf"},
        ):
            with self.subTest(fields=fields), self.assertRaises(RegistryError):
                assessment(**fields)
        self.assertIsNone(assessment(input_family="image").physical_capability)

    def test_assessment_is_immutable_deterministic_and_has_no_permission_flag(self):
        principal = AuthenticatedAccount.from_trusted_session(ACCOUNT, SESSION, Transport.WEB)
        grants = snapshot(WEB_GRANT)
        result = assessment(principal, snapshot=grants, schema_version=1)
        self.assertEqual(result, assessment(principal, snapshot=grants))
        self.assertEqual(result.schema_version, 1)
        self.assertNotIn(ACCOUNT.value, repr(result))
        self.assertNotIn(SESSION.value, repr(result))
        self.assertNotIn(WEB_GRANT.reference, repr(result))
        for field in ("allowed", "authorized", "admitted", "ready"):
            self.assertFalse(hasattr(result, field))
        with self.assertRaises(TypeError):
            bool(result)
        with self.assertRaises(TypeError):
            bool(result.paid_eligibility)
        with self.assertRaises(AttributeError):
            result.display_locale = "ru"
        with self.assertRaises(AttributeError):
            result.physical_capability.route = "/invalid"

    def test_v1_manifest_and_catalog_match_composed_http_evidence(self):
        manifest = build_http_capabilities()
        singles = {row["kind"]: row for row in manifest["operations"]}
        batches = {row["route"]: row for row in manifest["batch_operations"]}
        for operation, family, output, target, action in (
            ("image-to-png", "image", "png", "/api/v1/convert", "img:PNG"),
            ("docx-to-text", "docx", "txt", "/api/v1/convert", "docx:txt"),
            ("images-to-pdf", "image", "pdf", "/api/v1/images/pdf", None),
            ("merge-pdf", "pdf", "pdf", "/api/v1/pdf/merge", None),
            ("create-zip", "any_file", "zip", "/api/v1/zip/create", None),
        ):
            with self.subTest(operation=operation):
                capability = assessment(operation_id=operation, input_family=family,
                                        output_format=output).physical_capability
                self.assertEqual((capability.surface, capability.execution_mode), (manifest["surface"], "server"))
                self.assertEqual((capability.route, capability.action), (target, action))
                if capability.action is not None:
                    self.assertEqual((capability.route, capability.method), (manifest["route"], "POST"))
                    self.assertIn(capability.action, singles[family]["actions"])
                    self.assertIn(capability.action, SUPPORTED[family])
                    self.assertEqual(capability.input_extensions, tuple(singles[family]["input_extensions"]))
                else:
                    row = batches[capability.route]
                    self.assertEqual((capability.method, family, f".{output}"),
                                     (row["method"], row["input_kind"], row["output_extension"]))
                    self.assertEqual(capability.input_extensions, tuple(row["input_extensions"]))
                    self.assertEqual(capability.accept_any_file_type, row.get("accept_any_file_type", False))
                for extension in capability.input_extensions:
                    self.assertEqual(file_kind("synthetic" + extension), (family, extension))
        archive = assessment(operation_id="create-zip", input_family="any_file", output_format="zip")
        self.assertEqual(archive.physical_capability.input_extensions, ())
        self.assertTrue(archive.physical_capability.accept_any_file_type)

    def test_registry_ordinary_reinitialization_keeps_cached_rows_and_keys(self):
        result = assessment()
        row = result.physical_capability
        operation = row.operation
        original = (tuple(row), tuple(operation))
        keys = {row: operation}
        row.__init__(operation, "/invalid", "wrong", ())
        operation.__init__("different", "image", "png")
        self.assertEqual((tuple(row), tuple(operation)), original)
        self.assertIs(keys[row], operation)
        self.assertIs(assessment().physical_capability, row)

    def test_platform_imports_stay_out_of_existing_runtime(self):
        tree = ast.parse((REPO / "unfold_platform.py").read_text(encoding="utf-8"))
        allowed = {"typing", "unfold_identity", "unfold_locale", "unfold_policy", "unfold_registry"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertTrue(all(module.name in allowed for module in node.names))
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0)
                self.assertIn(node.module, allowed)
        files = list(REPO.glob("*.py")) + [REPO / "Dockerfile", REPO / ".dockerignore"]
        for directory in ("api", "services", "miniapp/src"):
            files.extend(path for path in (REPO / directory).rglob("*")
                         if path.suffix in {".py", ".ts", ".tsx", ".js", ".mjs", ".html"})
        files.extend((REPO / "miniapp").glob("*.html"))
        for path in files:
            if path.name != "unfold_platform.py":
                self.assertNotRegex(path.read_text(encoding="utf-8"), r"\bunfold_platform\b|\bassess_platform\b", str(path))
