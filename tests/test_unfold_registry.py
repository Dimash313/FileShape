"""Isolated registry contracts and representative V1 source parity."""

import ast
from pathlib import Path
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.routing import APIRoute

from api import conversion_catalog, server
from api.capability_manifest import build_http_capabilities
from config import Settings
from unfold_registry import (
    CapabilityUnavailable,
    RegistryError,
    SCHEMA_VERSION,
    V1_SUFFIX_CLASSIFICATION,
    _index,
    get_operation,
    lookup_capability,
)


REPO = Path(__file__).resolve().parents[1]
HTTP = {"surface": "http", "execution_mode": "server"}


class StringSubclass(str):
    pass


def http_capability(operation_id):
    operation = get_operation(operation_id)
    return lookup_capability(
        operation_id, input_family=operation.input_family, output_format=operation.output_format, **HTTP
    )


class RegistryTests(unittest.TestCase):
    def test_lookup_is_deterministic_and_returns_immutable_values(self):
        self.assertEqual(SCHEMA_VERSION, 1)
        row = http_capability("image-to-png")
        self.assertIs(row, http_capability("image-to-png"))
        self.assertIs(row.operation, get_operation("image-to-png", schema_version=1))
        self.assertEqual(row.operation, ("image-to-png", "image", "png"))
        self.assertIs(type(row.input_extensions), tuple)
        with self.assertRaises(AttributeError):
            row.route = "/elsewhere"
        with self.assertRaises(AttributeError):
            row.operation.operation_id = "different"
        with self.assertRaises(TypeError):
            row.input_extensions[0] = ".other"
        self.assertEqual(hash(row), hash(http_capability("image-to-png")))
        index = _index((("sample", "/api/v1/convert", "img:PNG"),))
        with self.assertRaises(TypeError):
            index["other"] = row

    def test_known_metadata_does_not_imply_other_surface_mode_or_pair_support(self):
        self.assertEqual(get_operation("merge-pdf").output_format, "pdf")
        query = {"input_family": "pdf", "output_format": "pdf", **HTTP}
        for field, values in (
            ("surface", ("web", "telegram-bot", "telegram-mini-app", "android", "ios")),
            ("execution_mode", ("local",)),
            ("input_family", ("image", "docx", "any_file")),
            ("output_format", ("txt", "png", "zip")),
        ):
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(CapabilityUnavailable):
                    lookup_capability("merge-pdf", **(query | {field: value}))
        self.assertEqual(lookup_capability("merge-pdf", **query).route, "/api/v1/pdf/merge")

    def test_operation_ids_and_versions_fail_closed(self):
        for value in (
            "no-such-tool", "img:PNG", "/api/v1/convert", "zip-extract", "Image-to-png",
            "image--to-png", "image-to-png\n", "іmage-to-png", "a" * 49,
            StringSubclass("image-to-png"), b"image-to-png", None, ["image-to-png"],
        ):
            with self.subTest(value=value), self.assertRaises(RegistryError):
                http_capability(value)
        for value in (None, True, 0, 2, "1", 1.0):
            with self.subTest(version=value):
                with self.assertRaises(RegistryError):
                    get_operation("merge-pdf", schema_version=value)
                with self.assertRaises(RegistryError):
                    lookup_capability("merge-pdf", input_family="pdf", output_format="pdf", **HTTP,
                                      schema_version=value)

    def test_malformed_lookup_fields_are_rejected_without_type_coercion(self):
        query = {"input_family": "image", "output_format": "png", **HTTP}
        for field, values in (
            ("input_family", ("IMAGE", "image ", ["image"])),
            ("output_format", (".png", StringSubclass("png"), True)),
            ("surface", ("HTTP", "http " * 100, b"http")),
            ("execution_mode", ("cloud", None, {"server"})),
        ):
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(RegistryError):
                    lookup_capability("image-to-png", **(query | {field: value}))

    def test_definition_rejects_duplicate_ids_and_ambiguous_http_targets(self):
        first = ("sample", "/api/v1/convert", "img:PNG")
        for second in (
            first,
            ("sample", "/api/v1/pdf/merge", None),
            ("alias", "/api/v1/convert", "img:PNG"),
        ):
            with self.subTest(second=second), self.assertRaises(RegistryError):
                _index((first, second))

    def test_definition_rejects_malformed_and_unreviewed_targets(self):
        for definitions in (
            [("sample", "/api/v1/convert", "img:PNG")],
            (("sample", "/api/v1/convert"),),
            ((True, "/api/v1/convert", "img:PNG"),),
            (("sample", ["/api/v1/convert"], "img:PNG"),),
            (("sample", "/api/v1/convert", ["img:PNG"]),),
            (("sample", "/api/v1/convert", "img:png"),),
            (("sample", "/api/v1/convert", "img:JPEG"),),
            (("sample", "/api/v1/convert", "zip:create"),),
            (("sample", "/api/v1/convert", None),),
            (("sample", "/api/v1/zip/create", "img:PNG"),),
            (("sample", "/api/v1/zip/extract", None),),
        ):
            with self.subTest(definitions=definitions), self.assertRaises(RegistryError):
                _index(definitions)

    def test_representative_single_file_actions_match_v1_manifest_and_allowlist(self):
        manifest = build_http_capabilities()
        single = {item["kind"]: item for item in manifest["operations"]}
        self.assertEqual(V1_SUFFIX_CLASSIFICATION, manifest["classification"])
        for operation_id, action, output in (
            ("image-to-png", "img:PNG", "png"), ("docx-to-text", "docx:txt", "txt"),
        ):
            with self.subTest(operation_id=operation_id):
                row = http_capability(operation_id)
                family = row.operation.input_family
                self.assertEqual((row.surface, row.route, row.method), (manifest["surface"], manifest["route"], "POST"))
                self.assertEqual((row.action, row.operation.output_format), (action, output))
                self.assertIn(row.action, single[family]["actions"])
                self.assertIn(row.action, conversion_catalog.SUPPORTED[family])
                self.assertEqual(row.input_extensions, tuple(single[family]["input_extensions"]))
                self.assertFalse(row.accept_any_file_type)

    def test_batch_routes_match_v1_with_distinct_any_file_semantics(self):
        manifest = build_http_capabilities()
        batches = {item["route"]: item for item in manifest["batch_operations"]}
        for operation_id, route in (
            ("images-to-pdf", "/api/v1/images/pdf"),
            ("merge-pdf", "/api/v1/pdf/merge"),
            ("create-zip", "/api/v1/zip/create"),
        ):
            with self.subTest(operation_id=operation_id):
                row = http_capability(operation_id)
                legacy = batches[route]
                self.assertIsNone(row.action)
                self.assertEqual((row.route, row.method), (route, legacy["method"]))
                self.assertEqual(row.operation.input_family, legacy["input_kind"])
                self.assertEqual("." + row.operation.output_format, legacy["output_extension"])
                self.assertEqual(row.input_extensions, tuple(legacy["input_extensions"]))
                self.assertIs(row.accept_any_file_type, legacy.get("accept_any_file_type", False))
        archive = http_capability("create-zip")
        self.assertEqual(archive.input_extensions, ())
        self.assertTrue(archive.accept_any_file_type)

    def test_described_v1_routes_still_require_authentication_and_admission(self):
        routes = {
            (route.path, method): route
            for route in server.api.routes if isinstance(route, APIRoute)
            for method in route.methods
        }
        for operation_id in ("image-to-png", "docx-to-text", "images-to-pdf", "merge-pdf", "create-zip"):
            with self.subTest(operation_id=operation_id):
                row = http_capability(operation_id)
                route = routes[row.route, row.method]
                admission, = (dep for dep in route.dependant.dependencies if dep.call is server.authorize_new_processing)
                self.assertTrue(any(dep.call is server.authenticated_user for dep in admission.dependencies))
        with patch.object(server, "get_settings", return_value=Settings(bot_token="synthetic-registry-fixture")):
            with self.assertRaises(HTTPException) as result:
                server.authenticated_user("")
        self.assertEqual(result.exception.status_code, 401)

    def test_registry_has_no_runtime_dependency_edges(self):
        tree = ast.parse((REPO / "unfold_registry.py").read_text(encoding="utf-8"))
        allowed = {"re", "types", "typing"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertTrue(all(entry.name in allowed for entry in node.names))
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0)
                self.assertIn(node.module, allowed)
        files = [REPO / name for name in ("main.py", "config.py", "unfold_locale.py",
                                         "unfold_identity.py", ".dockerignore", "Dockerfile")]
        for directory in ("api", "services"):
            files.extend((REPO / directory).rglob("*.py"))
        files.extend((REPO / "miniapp").glob("*.html"))
        for extension in (".ts", ".tsx", ".js", ".mjs", ".html"):
            files.extend((REPO / "miniapp" / "src").rglob(f"*{extension}"))
        for path in files:
            with self.subTest(path=path.relative_to(REPO)):
                self.assertNotRegex(path.read_text(encoding="utf-8"), r"\bunfold_registry\b|\bUnfoldRegistry\b")
