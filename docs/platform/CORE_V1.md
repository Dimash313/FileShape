# UnfoldCore v1

`OperationIntent` uses exact integer schema version `1` and the single reviewed logical pair `image-to-png`, `image` → `png`. It reuses UnfoldRegistry metadata and accepts the reviewed lowercase filename suffix hints `.jpeg`, `.jpg`, `.png` and `.webp`. A hint classifies a filename only. The execution adapter must validate the bytes independently. Options, batches, other pairs, filenames, paths and transport selections are outside the contract. [Core](../../unfold_core/__init__.py) · [Registry](REGISTRY_V1.md) · [Assignment #290](https://github.com/Dimash313/FileShape/issues/290)

| Observation | Contract |
| --- | --- |
| Success | A trusted future adapter calls `SuccessObservation.from_trusted_validation` after validating the actual output. It reports the intent, exact verified format `png` and an exact positive integer byte length through 2⁶³−1. The bound describes metadata representation and sets no processing limit. This in-process trust boundary checks the shape and consistency of the observation. Actual byte validation and provenance belong to the adapter. |
| Failure | `FailureObservation` contains the intent and a closed code: `invalid-input`, `conversion-failed` or `invalid-output`. It carries no byte length, format observation, raw exception, identifier or result data. |

Values are immutable, compare by typed fields, reject boolean coercion and have no pickle or state-restoration contract. There are no execution, rights, admission, readiness, or local/cloud fallback decisions. A synthetic observation exercises the contract without producing or validating a file.

Both observations revalidate all five intent fields and raise a fixed `CoreContractError` for missing or noncanonical data. Failures require a canonical `ErrorCode` member by identity. These checks protect the contract at construction within a trusted process. Arbitrary same-process code and subsequent reflective mutation are outside this boundary. [Audit correction #293](https://github.com/Dimash313/FileShape/issues/293)

The read-only fixture compares the existing V1 `POST /api/v1/convert` action `img:PNG`, exact source hints and the image port's `PNG` format and `.png` output suffix. The V1 manifest stays authoritative for HTTP. `SingleFileJobV1` governs its own envelope and keeps its wire contract, ownership and artifact references. The Core package has no V1 runtime imports or live callers and is outside the Docker runtime context. Removing it requires no data rollback. [V1 manifest](../CAPABILITY_MANIFEST_V1.md) · [Image port](../../services/image_module.py) · [V1 envelope](../JOB_ENVELOPE_V1.md) · [Tests](../../tests/test_unfold_core.py)

Later packages must prove real adapter equivalence, bounded local processing, explicit consent and no silent upload before claiming local support. Cloud, further operations and option schemas require separate evidence. Existing SEC/DATA/PAY and owner adoption gates for signed identity compatibility, trusted snapshots and acquired rights remain in effect. [Platform gates](PLATFORM_V1.md) · [Migration](../strategy/v2/MIGRATION.md#migration-and-implementation-roadmap)
