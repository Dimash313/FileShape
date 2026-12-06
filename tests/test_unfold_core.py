"""Synthetic Core contracts and read-only V1 compatibility evidence."""

import ast
import copy
from dataclasses import replace
import inspect
from pathlib import Path
import pickle
import unittest

from api.capability_manifest import build_http_capabilities
from api.conversion_catalog import SUPPORTED, file_kind
from services.image_module import ImageModulePort, image_module
from services.image_tools import IMAGE_FORMATS
from unfold_core import CoreContractError, ErrorCode, FailureObservation, OperationIntent, SuccessObservation
from unfold_registry import CapabilityUnavailable, get_operation, lookup_capability


REPO = Path(__file__).resolve().parents[1]
OPERATION = {"operation_id": "image-to-png", "input_family": "image", "output_format": "png"}


class StringSubclass(str):
    pass


class IntegerSubclass(int):
    pass


def make_intent(**changes):
    return OperationIntent(**(OPERATION | {"source_suffix": ".jpg"} | changes))


def restore_intent(fields):
    """Construct an exact-type fixture without calling the validated constructor."""
    intent = object.__new__(OperationIntent)
    for name, value in fields.items():
        object.__setattr__(intent, name, value)
    return intent


class CoreTests(unittest.TestCase):
    def test_intent_has_canonical_registry_metadata_and_deterministic_value_semantics(self):
        operation = get_operation("image-to-png")
        for suffix in (".jpeg", ".jpg", ".png", ".webp"):
            with self.subTest(suffix=suffix):
                intent = make_intent(source_suffix=suffix, schema_version=1)
                self.assertEqual((intent.operation_id, intent.input_family, intent.output_format), tuple(operation))
                self.assertEqual((intent.schema_version, intent.source_suffix), (1, suffix))
                self.assertEqual(intent, make_intent(source_suffix=suffix))
                self.assertIn(intent, {make_intent(source_suffix=suffix)})
        self.assertNotEqual(make_intent(source_suffix=".jpg"), make_intent(source_suffix=".png"))

    def test_intent_rejects_noncanonical_types_versions_and_unsupported_pairs(self):
        for name, values in (
            ("schema_version", (True, 1.0, "1", IntegerSubclass(1), None, 0, 2)),
            ("operation_id", ("img:PNG", "Image-to-png", "images-to-pdf", "docx-to-text",
                              "image-to-png\n", "x" * 8192, StringSubclass("image-to-png"))),
            ("input_family", ("IMAGE", "image/jpeg", "pdf", [], StringSubclass("image"))),
            ("output_format", ("PNG", ".png", "pdf", b"png", StringSubclass("png"))),
            ("source_suffix", ("", ".JPG", ".gif", ".jpg\n", "source.jpg", "../.jpg", "/.png",
                               "x" * 8192, ".јpg", b".jpg", StringSubclass(".jpg"))),
        ):
            for value in values:
                with self.subTest(field=name, value=repr(value)[:32]), self.assertRaises(CoreContractError):
                    make_intent(**{name: value})

    def test_paths_options_and_physical_route_are_excluded_from_intent(self):
        for fields in (
            {"options": {}}, {"quality": 90}, {"pages": ""}, {"source": "/tmp/source.jpg"},
            {"data": b"fixture"}, {"job_id": "synthetic"}, {"surface": "web"}, {"execution_mode": "local"},
        ):
            with self.subTest(fields=fields), self.assertRaises(TypeError):
                make_intent(**fields)
        intent = make_intent()
        for field in ("surface", "execution_mode", "authorized", "allowed", "admitted", "ready"):
            self.assertFalse(hasattr(intent, field))
        for surface, mode in (("web", "server"), ("telegram-mini-app", "server"), ("http", "local")):
            with self.subTest(surface=surface, mode=mode), self.assertRaises(CapabilityUnavailable):
                lookup_capability(**OPERATION, surface=surface, execution_mode=mode)

    def test_success_requires_explicit_trusted_output_observation(self):
        intent = make_intent(source_suffix=".webp")
        for token in (None, True, "verified", object()):
            with self.subTest(token=token), self.assertRaises(CoreContractError):
                SuccessObservation(intent, verified_format="png", byte_length=27, _validation=token)
        result = SuccessObservation.from_trusted_validation(intent, verified_format="png", byte_length=27)
        self.assertIs(result.intent, intent)
        self.assertEqual((result.verified_format, result.byte_length), ("png", 27))
        self.assertEqual(result, SuccessObservation.from_trusted_validation(
            make_intent(source_suffix=".webp"), verified_format="png", byte_length=27,
        ))
        with self.assertRaises(CoreContractError):
            replace(result, byte_length=28)
        self.assertFalse(hasattr(result, "code"))

    def test_observation_validates_format_size_and_intent_without_coercion(self):
        intent = make_intent()
        for fmt in ("PNG", "webp", "image/png", b"png", StringSubclass("png"), True):
            with self.subTest(fmt=fmt), self.assertRaises(CoreContractError):
                SuccessObservation.from_trusted_validation(intent, verified_format=fmt, byte_length=1)
        for size in (True, 0, -1, 1.0, float("nan"), "1", IntegerSubclass(1), 1 << 63):
            with self.subTest(size=size), self.assertRaises(CoreContractError):
                SuccessObservation.from_trusted_validation(intent, verified_format="png", byte_length=size)
        for size in (1, (1 << 63) - 1):
            self.assertEqual(
                SuccessObservation.from_trusted_validation(intent, verified_format="png", byte_length=size).byte_length,
                size,
            )
        for malformed in (OPERATION, object.__new__(OperationIntent), get_operation("image-to-png")):
            with self.subTest(kind=type(malformed).__name__):
                with self.assertRaises(CoreContractError):
                    SuccessObservation.from_trusted_validation(malformed, verified_format="png", byte_length=1)
                with self.assertRaises(CoreContractError):
                    FailureObservation(malformed, code=ErrorCode.INVALID_INPUT)

    def test_errors_are_closed_and_cannot_carry_success_or_raw_details(self):
        intent = make_intent()
        raw = "synthetic-sensitive-path.jpg"
        self.assertEqual(
            {code.value for code in ErrorCode}, {"invalid-input", "conversion-failed", "invalid-output"},
        )
        for code in ErrorCode:
            result = FailureObservation(intent, code=code)
            self.assertIs(result.code, code)
            self.assertFalse(hasattr(result, "byte_length"))
            self.assertFalse(hasattr(result, "verified_format"))
            self.assertNotIn(raw, repr(result))
        for code in ("invalid-input", ValueError(raw), raw, False, None):
            with self.subTest(kind=type(code).__name__), self.assertRaises(CoreContractError) as error:
                FailureObservation(intent, code=code)
            self.assertEqual(str(error.exception), "Unsupported Core error code")
        with self.assertRaises(TypeError):
            FailureObservation(intent, code=ErrorCode.INVALID_OUTPUT, verified_format="png", byte_length=1)
        with self.assertRaises(TypeError):
            SuccessObservation.from_trusted_validation(
                intent, verified_format="png", byte_length=1, code=ErrorCode.INVALID_OUTPUT,
            )
        with self.assertRaises(CoreContractError) as error:
            make_intent(source_suffix=raw)
        self.assertNotIn(raw, str(error.exception))

    def test_observations_reject_intent_missing_any_canonical_field(self):
        complete = OPERATION | {"schema_version": 1, "source_suffix": ".jpg"}
        partial_fields = [{key: value for key, value in complete.items() if key != missing}
                          for missing in complete]
        for fields in [{"source_suffix": ".jpg"}, *partial_fields]:
            intent = restore_intent(fields)
            expected = "^Expected a complete Core operation intent$"
            with self.subTest(fields=tuple(fields), kind="failure"), self.assertRaisesRegex(CoreContractError, expected):
                FailureObservation(intent, code=ErrorCode.INVALID_INPUT)
            with self.subTest(fields=tuple(fields), kind="success"), self.assertRaisesRegex(CoreContractError, expected):
                SuccessObservation.from_trusted_validation(intent, verified_format="png", byte_length=1)

    def test_observations_revalidate_every_field_of_fully_reconstructed_intents(self):
        complete = OPERATION | {"schema_version": 1, "source_suffix": ".jpg"}
        cases = (
            ({"schema_version": 2, "operation_id": "wrong", "input_family": "pdf", "output_format": "pdf"},
             "Unsupported Core schema version"),
            ({"schema_version": True}, "Unsupported Core schema version"),
            ({"schema_version": IntegerSubclass(1)}, "Unsupported Core schema version"),
            ({"operation_id": "docx-to-text"}, "Unsupported Core operation"),
            ({"operation_id": StringSubclass("image-to-png")}, "Unsupported Core operation"),
            ({"input_family": "pdf"}, "Unsupported Core format pair"),
            ({"input_family": StringSubclass("image")}, "Unsupported Core format pair"),
            ({"output_format": "pdf"}, "Unsupported Core format pair"),
            ({"output_format": StringSubclass("png")}, "Unsupported Core format pair"),
            ({"source_suffix": "synthetic-private.jpg"}, "Unsupported source suffix"),
            ({"source_suffix": StringSubclass(".jpg")}, "Unsupported source suffix"),
        )
        for changes, expected in cases:
            intent = restore_intent(complete | changes)
            with self.subTest(fields=tuple(changes)):
                for make_observation in (
                    lambda: FailureObservation(intent, code=ErrorCode.INVALID_INPUT),
                    lambda: SuccessObservation.from_trusted_validation(
                        intent, verified_format=str(intent.output_format), byte_length=1,
                    ),
                ):
                    with self.assertRaises(CoreContractError) as error:
                        make_observation()
                    self.assertEqual(str(error.exception), expected)

        valid = restore_intent(complete)
        original = make_intent()
        success = SuccessObservation.from_trusted_validation(valid, verified_format="png", byte_length=1)
        self.assertIs(success.intent, valid)
        self.assertEqual(success, SuccessObservation.from_trusted_validation(
            original, verified_format="png", byte_length=1,
        ))
        self.assertEqual(FailureObservation(valid, code=ErrorCode.INVALID_INPUT),
                         FailureObservation(original, code=ErrorCode.INVALID_INPUT))

    def test_failure_rejects_enum_nonmembers_and_preserves_canonical_repr_and_hash(self):
        intent = make_intent()
        blank = object.__new__(ErrorCode)
        impostor = object.__new__(ErrorCode)
        vars(impostor).update(vars(ErrorCode.INVALID_INPUT))
        self.assertEqual((impostor.name, impostor.value), ("INVALID_INPUT", "invalid-input"))
        for kind, code in (("blank", blank), ("reconstructed", impostor)):
            with self.subTest(kind=kind), self.assertRaisesRegex(CoreContractError, "^Unsupported Core error code$"):
                FailureObservation(intent, code=code)
        for code in ErrorCode:
            with self.subTest(code=code):
                failure = FailureObservation(intent, code=code)
                equivalent = FailureObservation(make_intent(), code=ErrorCode(code.value))
                self.assertIs(failure.code, code)
                self.assertEqual(repr(failure), repr(equivalent))
                self.assertEqual(hash(failure), hash(equivalent))
                self.assertIn(equivalent, {failure})

    def test_ordinary_reinitialization_preserves_state_and_hashes(self):
        intent = make_intent()
        success = SuccessObservation.from_trusted_validation(intent, verified_format="png", byte_length=27)
        failure = FailureObservation(intent, code=ErrorCode.INVALID_INPUT)
        for value, field, valid, invalid in (
            (intent, "source_suffix", ".webp", "../.webp"),
            (success, "byte_length", 42, -1),
            (failure, "code", ErrorCode.CONVERSION_FAILED, "invalid-input"),
        ):
            with self.subTest(kind=type(value).__name__):
                before = getattr(value, field)
                keys = {value}
                value.__init__()
                # Construction writes fields in __new__. The inherited initializer is a no-op.
                for replacement in (valid, invalid):
                    value.__init__(**{field: replacement})
                    self.assertEqual(getattr(value, field), before)
                for function in (copy.copy, copy.deepcopy, pickle.dumps, bool):
                    with self.assertRaises(TypeError):
                        function(value)
                with self.assertRaises(TypeError):
                    value.__setstate__({field: valid})
                with self.assertRaises(AttributeError):
                    setattr(value, field, valid)
                self.assertEqual(getattr(value, field), before)
                self.assertIn(value, keys)

    def test_v1_catalog_descriptor_and_typed_image_port_match_without_execution(self):
        manifest = build_http_capabilities()
        image = next(row for row in manifest["operations"] if row["kind"] == "image")
        descriptor = lookup_capability(**OPERATION, surface="http", execution_mode="server")
        self.assertEqual((descriptor.route, descriptor.method, descriptor.action),
                         (manifest["route"], "POST", "img:PNG"))
        self.assertEqual(descriptor.input_extensions, tuple(image["input_extensions"]))
        self.assertEqual(set(descriptor.input_extensions), {".jpeg", ".jpg", ".png", ".webp"})
        self.assertIn(descriptor.action, image["actions"])
        self.assertIn(descriptor.action, SUPPORTED["image"])
        for suffix in descriptor.input_extensions:
            intent = make_intent(source_suffix=suffix)
            self.assertEqual(file_kind("synthetic" + suffix), (intent.input_family, intent.source_suffix))
        self.assertIsInstance(image_module, ImageModulePort)
        self.assertEqual(tuple(inspect.signature(ImageModulePort.convert).parameters), ("self", "source", "target", "fmt"))
        _, port_format = descriptor.action.split(":")
        self.assertEqual(port_format, "PNG")
        self.assertEqual(IMAGE_FORMATS[port_format], "." + make_intent().output_format)

    def test_imports_stay_outside_runtime_sources(self):
        tree = ast.parse((REPO / "unfold_core" / "__init__.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.fail("Unexpected Core module import")
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0)
                self.assertIn(node.module, {"dataclasses", "enum", "unfold_registry"})
        paths = list(REPO.glob("*.py"))
        for directory in ("api", "services", "unfold_platform"):
            paths.extend((REPO / directory).rglob("*.py"))
        for path in paths:
            tree = ast.parse(path.read_bytes(), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    self.assertTrue(all(entry.name.partition(".")[0] != "unfold_core" for entry in node.names), path)
                elif isinstance(node, ast.ImportFrom) and node.module is not None:
                    self.assertNotEqual(node.module.partition(".")[0], "unfold_core", path)
