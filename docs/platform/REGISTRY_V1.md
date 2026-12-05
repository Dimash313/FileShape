# UnfoldRegistry v1

The isolated registry describes reviewed tool and transport capabilities. It uses schema version `1` and stable lowercase ASCII operation IDs with single hyphen delimiters, starting with a letter and limited to 48 characters. `get_operation` returns an immutable ID, input family and output format. `lookup_capability` requires an exact operation, input family, output format, surface and execution mode. Unknown versions, operation IDs and malformed fields raise `RegistryError`. A known operation with a valid but unverified combination raises `CapabilityUnavailable`. There is no fallback between surfaces, execution modes or formats. [Registry](../../unfold_registry.py) · [Assignment #281](https://github.com/Dimash313/FileShape/issues/281)

| Operation ID | Input family → output format | Implemented V1 HTTP descriptor |
| --- | --- | --- |
| `image-to-png` | `image` → `png` | `POST /api/v1/convert`, action `img:PNG` |
| `docx-to-text` | `docx` → `txt` | `POST /api/v1/convert`, action `docx:txt` |
| `images-to-pdf` | `image` → `pdf` | `POST /api/v1/images/pdf` |
| `merge-pdf` | `pdf` → `pdf` | `POST /api/v1/pdf/merge` |
| `create-zip` | `any_file` → `zip` | `POST /api/v1/zip/create` |

All listed rows describe `http` and `server` only. The batch descriptors have no single-file action. `input_extensions` is a tuple of filename-routing hints. For ZIP creation it is empty and `accept_any_file_type` is true, meaning no suffix restriction, including suffixless names. Normal V1 checks on bytes, names, counts and resources still apply. The existing V1 manifest and allowlist remain authoritative. The five rows are a reviewed sample of V1, so omission says only that the foundation has no evidence for that combination. [V1 manifest contract](../CAPABILITY_MANIFEST_V1.md) · [V1 allowlist](../../api/conversion_catalog.py) · [Compatibility tests](../../tests/test_unfold_registry.py)

Known operation metadata describes a tool. A descriptor records source-level implementation for the exact transport. Standalone Web, Bot, Mini App, Android, iOS and local execution require separate evidence. A match supplies no authorization, entitlement, admission decision or runtime readiness. The registry reads no services and performs no dispatch. Expand it only with reviewed operation/format and transport evidence, preserving IDs and versioning breaking schema changes. Policy, resource limits, full coverage, publication and runtime wiring are separate work. [Architecture](../strategy/v2/ARCHITECTURE.md#hybrid-architecture) · [Migration](../strategy/v2/MIGRATION.md#migration-and-implementation-roadmap)
