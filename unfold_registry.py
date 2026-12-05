"""Isolated registry of operation metadata and reviewed V1 HTTP descriptors."""

import re
from types import MappingProxyType
from typing import NamedTuple


SCHEMA_VERSION = 1
V1_SUFFIX_CLASSIFICATION = "filename_suffix_for_routing_only"

_ID = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
_INPUT_FAMILIES = frozenset(("image", "pdf", "docx", "any_file"))
_OUTPUT_FORMATS = frozenset(("png", "pdf", "txt", "zip"))
_SURFACES = frozenset(("http", "web", "telegram-bot", "telegram-mini-app", "android", "ios"))
_MODES = frozenset(("server", "local"))

_CONVERT = "/api/v1/convert"
_IMAGE_SUFFIXES = (".jpeg", ".jpg", ".png", ".webp")
# Only the reviewed pairs below have V1 HTTP descriptors in this package.
_V1_TARGETS = MappingProxyType({
    (_CONVERT, "img:PNG"): ("image", "png", _IMAGE_SUFFIXES),
    (_CONVERT, "docx:txt"): ("docx", "txt", (".docx",)),
    ("/api/v1/images/pdf", None): ("image", "pdf", _IMAGE_SUFFIXES),
    ("/api/v1/pdf/merge", None): ("pdf", "pdf", (".pdf",)),
    ("/api/v1/zip/create", None): ("any_file", "zip", ()),
})


class RegistryError(ValueError):
    """Invalid registry query, version, or definition."""


class CapabilityUnavailable(RegistryError):
    """A known operation has no verified descriptor for the requested combination."""


class Operation(NamedTuple):
    operation_id: str
    input_family: str
    output_format: str


class V1HttpCapability(NamedTuple):
    operation: Operation
    route: str
    action: str | None
    input_extensions: tuple[str, ...]

    @property
    def surface(self) -> str:
        return "http"

    @property
    def execution_mode(self) -> str:
        return "server"

    @property
    def method(self) -> str:
        return "POST"

    @property
    def accept_any_file_type(self) -> bool:
        return self.operation.input_family == "any_file"


def _canonical_id(value: object) -> bool:
    return type(value) is str and len(value) <= 48 and _ID.fullmatch(value) is not None


def _listed(value: object, allowed: frozenset[str]) -> bool:
    return type(value) is str and len(value) <= 32 and value in allowed


def _index(definitions: tuple[tuple[str, str, str | None], ...]) -> MappingProxyType[str, V1HttpCapability]:
    if type(definitions) is not tuple:
        raise RegistryError("Expected an immutable registry definition")
    by_id: dict[str, V1HttpCapability] = {}
    targets: set[tuple[str, str | None]] = set()
    for definition in definitions:
        if type(definition) is not tuple or len(definition) != 3:
            raise RegistryError("Invalid registry definition")
        operation_id, route, action = definition
        if not _canonical_id(operation_id):
            raise RegistryError("Invalid operation ID")
        if type(route) is not str or len(route) > 32:
            raise RegistryError("Invalid V1 HTTP route")
        if action is not None and (type(action) is not str or len(action) > 32):
            raise RegistryError("Invalid V1 HTTP action")
        target = (route, action)
        metadata = _V1_TARGETS.get(target)
        if metadata is None:
            raise RegistryError("Unknown V1 HTTP target")
        if operation_id in by_id or target in targets:
            raise RegistryError("Duplicate operation ID or ambiguous V1 HTTP target")
        input_family, output_format, extensions = metadata
        operation = Operation(operation_id, input_family, output_format)
        by_id[operation_id] = V1HttpCapability(operation, route, action, extensions)
        targets.add(target)
    return MappingProxyType(by_id)


_HTTP_CAPABILITIES = _index((
    ("image-to-png", _CONVERT, "img:PNG"),
    ("docx-to-text", _CONVERT, "docx:txt"),
    ("images-to-pdf", "/api/v1/images/pdf", None),
    ("merge-pdf", "/api/v1/pdf/merge", None),
    ("create-zip", "/api/v1/zip/create", None),
))


def _lookup(operation_id: str, schema_version: int) -> V1HttpCapability:
    if type(schema_version) is not int or schema_version != SCHEMA_VERSION:
        raise RegistryError("Unsupported registry schema version")
    if not _canonical_id(operation_id) or operation_id not in _HTTP_CAPABILITIES:
        raise RegistryError("Unknown or malformed operation ID")
    return _HTTP_CAPABILITIES[operation_id]


def get_operation(operation_id: str, *, schema_version: int = SCHEMA_VERSION) -> Operation:
    """Return known tool metadata without asserting support on any surface."""
    return _lookup(operation_id, schema_version).operation


def lookup_capability(
    operation_id: str, *, input_family: str, output_format: str, surface: str, execution_mode: str,
    schema_version: int = SCHEMA_VERSION,
) -> V1HttpCapability:
    """Return the exact reviewed descriptor or deny the requested combination."""
    row = _lookup(operation_id, schema_version)
    if not (_listed(input_family, _INPUT_FAMILIES) and _listed(output_format, _OUTPUT_FORMATS)
            and _listed(surface, _SURFACES) and _listed(execution_mode, _MODES)):
        raise RegistryError("Malformed or unknown capability descriptor")
    if (input_family != row.operation.input_family or output_format != row.operation.output_format
            or surface != row.surface or execution_mode != row.execution_mode):
        raise CapabilityUnavailable("Requested capability is unavailable in this registry")
    return row
