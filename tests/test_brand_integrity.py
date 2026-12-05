"""Verify the owner-approved FileUnfold master as part of the normal suite."""

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
MANIFEST_NAME = "MANIFEST.sha256.json"
APPROVED_MANIFEST_SHA256 = "b666f600f38e00cdee0718f817b12ddaaab50de647c099fb4f9f483466624b51"
HANDOFF_HASHES = {
    "HANDOFF.md": "8a053aa2a962b64768596cad5f4538a2e75eb36e6a472ba1971cbbe5cacba2f8",
    "verify_brand.py": "5e9bc8a0ab59bea81641f788a908ee6bd491d2549e0c140a572c5f5f23d3cd44",
}
SAFE_COMPONENT = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]*")
RESERVED_COMPONENT = re.compile(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?", re.IGNORECASE)
SHA256 = re.compile(r"[a-f0-9]{64}")


def read_regular_file(path: Path) -> bytes:
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(f"Expected a regular file: {path}")
    return path.read_bytes()


def read_approved_handoff(root: Path) -> dict[str, bytes]:
    docs = root / "docs"
    brand = docs / "brand"
    for directory in (docs, brand):
        if not stat.S_ISDIR(directory.lstat().st_mode):
            raise ValueError(f"Expected a real directory: {directory}")

    approved = {}
    for name, digest in HANDOFF_HASHES.items():
        data = read_regular_file(brand / name)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Brand control file SHA-256 mismatch: {name!r}")
        approved[name] = data
    return approved


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate manifest key: {key!r}")
        result[key] = value
    return result


def verify_brand(root: Path, manifest_sha256: str) -> int:
    if not stat.S_ISDIR(root.lstat().st_mode):
        raise ValueError(f"Expected a real directory: {root}")
    manifest = read_regular_file(root / MANIFEST_NAME)
    if hashlib.sha256(manifest).hexdigest() != manifest_sha256:
        raise ValueError("Brand manifest SHA-256 mismatch")

    document = json.loads(manifest, object_pairs_hook=unique_object)
    if not isinstance(document, dict) or not isinstance(document.get("files"), dict):
        raise ValueError("Expected a manifest files object")
    files = document["files"]
    directories = set()
    for name, digest in files.items():
        if any(
            not SAFE_COMPONENT.fullmatch(part) or part.endswith(".") or RESERVED_COMPONENT.fullmatch(part)
            for part in name.split("/")
        ):
            raise ValueError(f"Unsafe manifest path: {name!r}")
        if not isinstance(digest, str) or not SHA256.fullmatch(digest):
            raise ValueError(f"Invalid SHA-256 for {name!r}")
        directories.update(parent.as_posix() for parent in PurePosixPath(name).parents if parent.parts)

    expected_files = {*files, MANIFEST_NAME}
    paths = expected_files | directories
    if len({path.casefold() for path in paths}) != len(files) + len(directories) + 1:
        raise ValueError("Conflicting manifest paths")

    actual = set()
    pending = [root]
    while pending:
        for entry in pending.pop().iterdir():
            name = entry.relative_to(root).as_posix()
            mode = entry.lstat().st_mode
            if stat.S_ISREG(mode):
                actual.add(name)
            elif stat.S_ISDIR(mode) and name in directories:
                pending.append(entry)
            else:
                raise ValueError(f"Unexpected brand entry: {name!r}")

    if actual != expected_files:
        missing = sorted(expected_files - actual)
        extra = sorted(actual - expected_files)
        raise ValueError(f"Brand coverage mismatch (missing={missing}, extra={extra})")
    for name, digest in files.items():
        if hashlib.sha256(read_regular_file(root / name)).hexdigest() != digest:
            raise ValueError(f"Brand resource SHA-256 mismatch: {name!r}")
    return len(files)


class ApprovedBrandTests(unittest.TestCase):
    def test_canonical_assets_match_approved_manifest(self):
        branding = REPO_ROOT / "branding"
        fileunfold = branding / "fileunfold"
        for parent in (branding, fileunfold):
            self.assertTrue(stat.S_ISDIR(parent.lstat().st_mode), str(parent))
        self.assertEqual(verify_brand(fileunfold / "v1", APPROVED_MANIFEST_SHA256), 187)

    def test_original_handoff_files_match_approved_bytes(self):
        read_approved_handoff(REPO_ROOT)


class HandoffPathTests(unittest.TestCase):
    def setUp(self):
        self.temporary = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.checkout = self.temporary / "checkout"
        self.docs = self.checkout / "docs"
        self.brand = self.docs / "brand"
        self.brand.mkdir(parents=True)
        for name, data in read_approved_handoff(REPO_ROOT).items():
            (self.brand / name).write_bytes(data)

    def replace_with_symlink(self, path: Path):
        is_directory = path.is_dir()
        matching_target = path.rename(self.temporary / "matching-target")
        path.symlink_to(matching_target, target_is_directory=is_directory)

    def test_accepts_approved_bytes_at_normal_paths(self):
        read_approved_handoff(self.checkout)

    def test_rejects_symlinked_docs(self):
        self.replace_with_symlink(self.docs)
        with self.assertRaisesRegex(ValueError, f"Expected a real directory: {re.escape(str(self.docs))}$"):
            read_approved_handoff(self.checkout)

    def test_rejects_symlinked_brand_directory(self):
        self.replace_with_symlink(self.brand)
        with self.assertRaisesRegex(ValueError, f"Expected a real directory: {re.escape(str(self.brand))}$"):
            read_approved_handoff(self.checkout)

    def test_rejects_symlinked_handoff_file(self):
        handoff = self.brand / "HANDOFF.md"
        self.replace_with_symlink(handoff)
        with self.assertRaisesRegex(ValueError, f"Expected a regular file: {re.escape(str(handoff))}$"):
            read_approved_handoff(self.checkout)

    def test_rejects_symlinked_original_verifier(self):
        verifier = self.brand / "verify_brand.py"
        self.replace_with_symlink(verifier)
        with self.assertRaisesRegex(ValueError, f"Expected a regular file: {re.escape(str(verifier))}$"):
            read_approved_handoff(self.checkout)


class BrandIntegrityNegativeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.resource = self.root / "asset.svg"
        self.resource.write_bytes(b"approved fixture")
        self.digest = hashlib.sha256(self.resource.read_bytes()).hexdigest()
        self.pin = self.write_manifest(json.dumps({"files": {"asset.svg": self.digest}}))

    def write_manifest(self, text: str) -> str:
        data = text.encode("utf-8")
        (self.root / MANIFEST_NAME).write_bytes(data)
        return hashlib.sha256(data).hexdigest()

    def test_rejects_changed_manifest(self):
        manifest = self.root / MANIFEST_NAME
        manifest.write_bytes(manifest.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "Brand manifest SHA-256 mismatch"):
            verify_brand(self.root, self.pin)

    def test_rejects_missing_resource(self):
        self.resource.unlink()
        with self.assertRaisesRegex(ValueError, "missing=.*asset.svg"):
            verify_brand(self.root, self.pin)

    def test_rejects_extra_resource(self):
        (self.root / "extra.svg").write_bytes(b"unexpected fixture")
        with self.assertRaisesRegex(ValueError, "extra=.*extra.svg"):
            verify_brand(self.root, self.pin)

    def test_rejects_altered_resource(self):
        self.resource.write_bytes(b"changed fixture")
        with self.assertRaisesRegex(ValueError, "Brand resource SHA-256 mismatch"):
            verify_brand(self.root, self.pin)

    def test_rejects_duplicate_manifest_key(self):
        entry = f'"asset.svg": "{self.digest}"'
        pin = self.write_manifest('{"files": {' + entry + ", " + entry + "}}")
        with self.assertRaisesRegex(ValueError, "Duplicate manifest key"):
            verify_brand(self.root, pin)

    def test_rejects_conflicting_manifest_paths(self):
        for names in (("asset.svg", "ASSET.svg"), ("nested/a", "Nested/b"), ("asset.svg", "asset.svg/nested")):
            with self.subTest(names=names):
                pin = self.write_manifest(json.dumps({"files": dict.fromkeys(names, self.digest)}))
                with self.assertRaisesRegex(ValueError, "Conflicting manifest paths"):
                    verify_brand(self.root, pin)

    def test_rejects_unsafe_manifest_paths(self):
        for name in ("../asset.svg", "/asset.svg", "nested/./asset.svg", "nested//asset.svg", "C:/asset.svg",
                     "nested\\asset.svg", "asset.svg\x00", "nested/CON.svg", "nested./asset.svg"):
            with self.subTest(name=name):
                pin = self.write_manifest(json.dumps({"files": {name: self.digest}}))
                with self.assertRaisesRegex(ValueError, "Unsafe manifest path"):
                    verify_brand(self.root, pin)

    def test_rejects_invalid_resource_digest(self):
        pin = self.write_manifest(json.dumps({"files": {"asset.svg": "0"}}))
        with self.assertRaisesRegex(ValueError, "Invalid SHA-256"):
            verify_brand(self.root, pin)

    def test_rejects_symlink_resource(self):
        outside = Path(self.enterContext(tempfile.TemporaryDirectory())) / "same-bytes.svg"
        outside.write_bytes(self.resource.read_bytes())
        self.resource.unlink()
        self.resource.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "Unexpected brand entry"):
            verify_brand(self.root, self.pin)

    def test_rejects_symlinked_manifest(self):
        manifest = self.root / MANIFEST_NAME
        outside = Path(self.enterContext(tempfile.TemporaryDirectory())) / manifest.name
        manifest.replace(outside)
        manifest.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "Expected a regular file"):
            verify_brand(self.root, self.pin)

    def test_rejects_symlinked_directory(self):
        outside = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (outside / self.resource.name).write_bytes(self.resource.read_bytes())
        (self.root / "nested").symlink_to(outside, target_is_directory=True)
        pin = self.write_manifest(json.dumps({"files": {"nested/asset.svg": self.digest}}))
        with self.assertRaisesRegex(ValueError, "Unexpected brand entry"):
            verify_brand(self.root, pin)
