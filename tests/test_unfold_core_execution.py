"""Real V1 equivalence and failure handling for the isolated execution adapter."""

import ast
from io import BytesIO
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
import zlib

from PIL import Image
from PIL import _webp

from api.worker import execute as execute_v1
from services.image_module import ImageModulePort
from unfold_core import CoreContractError, ErrorCode, FailureObservation, OperationIntent, SuccessObservation
import unfold_core_execution as adapter


REPO = Path(__file__).resolve().parents[1]


def make_intent(suffix=".png"):
    return OperationIntent(operation_id="image-to-png", input_family="image", output_format="png",
                           source_suffix=suffix)


def image_bytes(format="PNG", *, mode="RGB", size=(15, 9), orientation=None, animated=False):
    with Image.new(mode, size, "blue") as image, BytesIO() as buffer:
        image.paste((227, 81, 12, 84) if mode == "RGBA" else (227, 81, 12), (1, 2, 10, 6))
        if animated:
            with Image.new(mode, size, "yellow") as second:
                image.save(buffer, format, save_all=True, append_images=[second], duration=100)
        elif orientation is not None:
            exif = image.getexif()
            exif[274] = orientation
            image.save(buffer, format, exif=exif)
        else:
            image.save(buffer, format)
        return buffer.getvalue()


def corrupt_pixel_stream(png):
    """Keep the PNG container and CRC valid while making its compressed pixels undecodable."""
    start = png.index(b"IDAT")
    size, = struct.unpack_from(">I", png, start - 4)
    end = start + 4 + size
    chunk = b"IDAT" + bytes(size)
    return png[:start] + chunk + struct.pack(">I", zlib.crc32(chunk)) + png[end + 4:]


def png_chunk(kind, payload):
    chunk = kind + payload
    return struct.pack(">I", len(payload)) + chunk + struct.pack(">I", zlib.crc32(chunk))


def webp_chunk(kind, payload):
    return kind + struct.pack("<I", len(payload)) + payload + bytes(len(payload) % 2)


def webp_riff(chunks):
    return b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WEBP" + chunks


class CoreExecutionTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.work = self.root / "workspace"
        self.work.mkdir(mode=0o700)
        self.source = self.work / "source.png"
        self.target = self.work / "converted.png"
        self.input_bytes = image_bytes()

    def assert_failure(self, result, code):
        self.assertIs(type(result), FailureObservation)
        self.assertIs(result.code, code)
        self.assertFalse(hasattr(result, "byte_length"))
        self.assertNotIn(str(self.root), repr(result))
        self.assertNotIn("private-detail", repr(result))

    def assert_stage_clean(self):
        self.assertEqual(list(self.work.glob(".unfold-png-*")), [])

    def test_real_port_is_equivalent_to_v1_for_supported_formats(self):
        fixtures = (
            (".jpg", image_bytes("JPEG")), (".jpeg", image_bytes("JPEG", orientation=6)),
            (".png", image_bytes(mode="RGBA")), (".webp", image_bytes("WEBP")),
        )
        for index, (suffix, original) in enumerate(fixtures):
            with self.subTest(suffix=suffix):
                actual = self.root / f"actual-{index}"
                legacy = self.root / f"v1-{index}"
                for directory in (actual, legacy):
                    directory.mkdir(mode=0o700)
                    (directory / ("source" + suffix)).write_bytes(original)

                intent = make_intent(suffix)
                observation = adapter.execute_image_to_png(intent, actual)
                v1 = execute_v1({"operation": "single", "work": str(legacy),
                                 "suffix": suffix, "action": "img:PNG", "pages": ""})
                expected = legacy / v1["filename"]
                output = actual / "converted.png"
                self.assertTrue(v1["ok"])
                self.assertIs(type(observation), SuccessObservation)
                self.assertIs(observation.intent, intent)
                self.assertEqual(observation.verified_format, "png")
                self.assertEqual(observation.byte_length, v1["bytes"])
                self.assertEqual(observation.byte_length, output.stat().st_size)
                self.assertEqual(output.read_bytes(), expected.read_bytes())
                with Image.open(output) as got, Image.open(expected) as baseline:
                    self.assertEqual((got.format, got.size, got.mode, got.n_frames),
                                     ("PNG", baseline.size, baseline.mode, 1))
                    self.assertEqual(got.tobytes(), baseline.tobytes())
                    if suffix == ".png":
                        self.assertEqual(got.getpixel((2, 3)), (227, 81, 12, 84))
                    if suffix == ".jpeg":
                        self.assertEqual(got.size, (9, 15))
                self.assertEqual((actual / ("source" + suffix)).read_bytes(), original)
                self.assertEqual({path.name for path in actual.iterdir()}, {"source" + suffix, "converted.png"})
                self.assertEqual(output.stat().st_nlink, 1)
                for field in ("allowed", "authorized", "execution_mode", "surface", "ready"):
                    self.assertFalse(hasattr(observation, field))

    def test_malformed_intents_are_rejected_before_workspace_or_port(self):
        malformed = object.__new__(OperationIntent)
        object.__setattr__(malformed, "source_suffix", "../../fixture")
        reconstructed = make_intent()
        object.__setattr__(reconstructed, "source_suffix", "../private-detail")
        with patch.object(adapter, "_check_workspace") as filesystem:
            port = Mock(spec=ImageModulePort)
            for value in (None, {"source_suffix": ".png"}, malformed, reconstructed):
                with self.subTest(kind=type(value).__name__), self.assertRaises(CoreContractError) as error:
                    adapter.execute_image_to_png(value, self.work, port=port)
                self.assertNotIn("private-detail", str(error.exception))
            filesystem.assert_not_called()
            port.convert.assert_not_called()

    def test_rejects_malformed_mislabeled_truncated_and_multiframe_input(self):
        cases = (
            b"", b"not an image", image_bytes("JPEG"), image_bytes("GIF"),
            self.input_bytes[:-5], corrupt_pixel_stream(self.input_bytes), image_bytes(animated=True),
        )
        for data in cases:
            with self.subTest(header=data[:8], size=len(data)):
                self.source.write_bytes(data)
                port = Mock(spec=ImageModulePort)
                with patch.object(adapter.Image, "open", wraps=Image.open) as opener:
                    self.assert_failure(adapter.execute_image_to_png(make_intent(), self.work, port=port),
                                        ErrorCode.INVALID_INPUT)
                    self.assertTrue(all(call.kwargs.get("formats") == ("PNG",) for call in opener.call_args_list))
                port.convert.assert_not_called()
                self.assertFalse(self.target.exists())
                self.assertEqual(self.source.read_bytes(), data)
        for suffix, format in ((".jpg", "JPEG"), (".webp", "WEBP")):
            with self.subTest(suffix=suffix):
                data = image_bytes(format, animated=(format == "WEBP"))
                (self.work / ("source" + suffix)).write_bytes(data if format == "WEBP" else data[:-2])
                self.assert_failure(adapter.execute_image_to_png(make_intent(suffix), self.work),
                                    ErrorCode.INVALID_INPUT)
        self.assert_stage_clean()

    def test_invalid_workspaces_and_source_aliases_are_rejected(self):
        self.source.write_bytes(self.input_bytes)
        link = self.root / "link"
        link.symlink_to(self.work, target_is_directory=True)
        port = Mock(spec=ImageModulePort)
        for workspace in (str(self.work), Path("workspace"), Path("/"), link, link / "missing",
                          self.work / ".." / "workspace", self.source):
            with self.subTest(workspace=workspace):
                self.assert_failure(adapter.execute_image_to_png(make_intent(), workspace, port=port),
                                    ErrorCode.INVALID_INPUT)
        self.work.chmod(0o750)
        self.assert_failure(adapter.execute_image_to_png(make_intent(), self.work, port=port), ErrorCode.INVALID_INPUT)
        self.work.chmod(0o700)
        outsider = self.root / "outside.png"
        outsider.write_bytes(self.input_bytes)
        for create in (lambda: self.source.symlink_to(outsider), lambda: os.link(outsider, self.source),
                       lambda: os.mkfifo(self.source)):
            self.source.unlink()
            create()
            self.assert_failure(adapter.execute_image_to_png(make_intent(), self.work, port=port),
                                ErrorCode.INVALID_INPUT)
            self.assertEqual(outsider.read_bytes(), self.input_bytes)
        port.convert.assert_not_called()
        self.assert_stage_clean()

    def test_existing_targets_are_preserved_including_aliases_and_dangling_links(self):
        self.source.write_bytes(self.input_bytes)
        port = Mock(spec=ImageModulePort)
        for create in (
            lambda: self.target.write_bytes(b"preexisting"),
            lambda: self.target.symlink_to(self.source),
            lambda: self.target.symlink_to(self.root / "absent"),
            lambda: os.link(self.source, self.target),
        ):
            with self.subTest(create=create):
                create()
                before = self.target.lstat()
                self.assert_failure(adapter.execute_image_to_png(make_intent(), self.work, port=port),
                                    ErrorCode.INVALID_OUTPUT)
                after = self.target.lstat()
                self.assertEqual((after.st_ino, after.st_size, after.st_mode),
                                 (before.st_ino, before.st_size, before.st_mode))
                if not self.target.is_symlink() and before.st_nlink == 1:
                    self.assertEqual(self.target.read_bytes(), b"preexisting")
                self.target.unlink()
        self.assertEqual(self.source.read_bytes(), self.input_bytes)
        port.convert.assert_not_called()
        self.assert_stage_clean()

    def test_reference_envelope_is_enforced_before_pixel_decode(self):
        self.source.write_bytes(self.input_bytes)
        port = Mock(spec=ImageModulePort)
        for limit, value in (("_MAX_INPUT_BYTES", len(self.input_bytes) - 1), ("_MAX_PIXELS", 134), ("_MAX_EDGE", 14)):
            with self.subTest(limit=limit), patch.object(adapter, limit, value), patch(
                "PIL.PngImagePlugin.PngImageFile.load", side_effect=AssertionError("decoded"),
            ) as decode:
                self.assert_failure(adapter.execute_image_to_png(make_intent(), self.work, port=port),
                                    ErrorCode.INVALID_INPUT)
                decode.assert_not_called()
        port.convert.assert_not_called()
        # A staged PNG larger than the artificial byte budget never reaches its parser.
        port.convert.side_effect = lambda source, target, fmt: target.write_bytes(self.input_bytes)
        with patch.object(adapter, "_MAX_OUTPUT_BYTES", len(self.input_bytes) - 1), patch.object(
            adapter.Image, "open", wraps=Image.open,
        ) as opener:
            self.assert_failure(adapter.execute_image_to_png(make_intent(), self.work, port=port),
                                ErrorCode.INVALID_OUTPUT)
            self.assertEqual(opener.call_count, 3)  # preflight, full input decode, V1 input format check
        self.assertFalse(self.target.exists())
        self.assert_stage_clean()

    def test_port_failure_redacts_details_and_removes_partial_stage(self):
        self.source.write_bytes(self.input_bytes)

        def fail(source, target, fmt):
            self.assertEqual((source, fmt), (self.source, "PNG"))
            self.assertEqual(target.parent.parent, self.work)
            self.assertFalse(self.target.exists())
            target.write_bytes(b"partial")
            raise RuntimeError(f"private-detail: {target}")

        port = Mock(spec=ImageModulePort)
        port.convert.side_effect = fail
        self.assert_failure(adapter.execute_image_to_png(make_intent(), self.work, port=port),
                            ErrorCode.CONVERSION_FAILED)
        port.convert.assert_called_once()
        self.assertFalse(self.target.exists())
        self.assertEqual(self.source.read_bytes(), self.input_bytes)
        self.assert_stage_clean()

    def test_invalid_outputs_and_noop_are_never_published(self):
        self.source.write_bytes(self.input_bytes)
        oversized = image_bytes(size=(1024, 1024))
        elongated = image_bytes(size=(2049, 1))
        for label, output in (
            ("no output", None), ("empty", b""), ("mislabeled", image_bytes("JPEG")),
            ("truncated", self.input_bytes[:-4]), ("bad pixels", corrupt_pixel_stream(self.input_bytes)),
            ("animated", image_bytes(animated=True)), ("pixels", oversized), ("edge", elongated),
            ("extra after IEND", self.input_bytes + self.input_bytes[-12:]),
        ):
            with self.subTest(label=label):
                port = Mock(spec=ImageModulePort)
                port.convert.return_value = None
                if output is not None:
                    port.convert.side_effect = lambda source, target, fmt: target.write_bytes(output)
                self.assert_failure(adapter.execute_image_to_png(make_intent(), self.work, port=port),
                                    ErrorCode.INVALID_OUTPUT)
                self.assertFalse(self.target.exists())
                self.assert_stage_clean()
        self.assertEqual(self.source.read_bytes(), self.input_bytes)

    def test_special_staged_files_and_late_destination_collision_fail_closed(self):
        self.source.write_bytes(self.input_bytes)
        port = Mock(spec=ImageModulePort)
        for output in (
            lambda source, target, fmt: target.symlink_to(source),
            lambda source, target, fmt: os.link(source, target),
            lambda source, target, fmt: target.mkdir(),
            lambda source, target, fmt: os.mkfifo(target),
        ):
            with self.subTest(output=output):
                port.convert.side_effect = output
                self.assert_failure(adapter.execute_image_to_png(make_intent(), self.work, port=port),
                                    ErrorCode.INVALID_OUTPUT)
                self.assertFalse(self.target.exists())
                self.assert_stage_clean()

        def collide(source, target, fmt):
            target.write_bytes(self.input_bytes)
            self.target.write_bytes(b"independent destination")

        port.convert.side_effect = collide
        self.assert_failure(adapter.execute_image_to_png(make_intent(), self.work, port=port),
                            ErrorCode.INVALID_OUTPUT)
        self.assertEqual(self.target.read_bytes(), b"independent destination")
        self.assertEqual(self.source.read_bytes(), self.input_bytes)
        self.assert_stage_clean()

    def test_imports_are_one_way_and_do_not_reach_runtime_entry_points(self):
        implementation = REPO / "unfold_core_execution" / "__init__.py"
        allowed = {"os", "pathlib", "stat", "struct", "tempfile", "warnings", "zlib", "PIL", "services.image_module",
                   "services.image_tools", "services.upload_validation", "unfold_core"}
        for node in ast.walk(ast.parse(implementation.read_bytes())):
            if isinstance(node, ast.Import):
                self.assertTrue(all(module.name in allowed for module in node.names))
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0)
                self.assertIn(node.module, allowed)
        paths = list(REPO.glob("*.py"))
        for directory in ("api", "services", "unfold_core", "unfold_platform"):
            paths.extend((REPO / directory).rglob("*.py"))
        for path in paths:
            for node in ast.walk(ast.parse(path.read_bytes())):
                if isinstance(node, ast.Import):
                    self.assertTrue(all(alias.name.partition(".")[0] != "unfold_core_execution"
                                        for alias in node.names), path)
                elif isinstance(node, ast.ImportFrom) and node.module is not None:
                    self.assertNotEqual(node.module.partition(".")[0], "unfold_core_execution", path)

    def test_webp_bounds_are_checked_before_native_decoder_construction(self):
        source = self.work / "source.webp"
        source.write_bytes(image_bytes("WEBP"))
        for limit, value in (("_MAX_PIXELS", 134), ("_MAX_EDGE", 14)):
            with self.subTest(limit=limit), patch.object(adapter, limit, value), patch.object(
                _webp, "WebPAnimDecoder", wraps=_webp.WebPAnimDecoder,
            ) as decoder:
                port = Mock(spec=ImageModulePort)
                self.assert_failure(adapter.execute_image_to_png(make_intent(".webp"), self.work, port=port),
                                    ErrorCode.INVALID_INPUT)
                decoder.assert_not_called()
                port.convert.assert_not_called()
        with patch.object(_webp, "WebPAnimDecoder", wraps=_webp.WebPAnimDecoder) as decoder:
            self.assertIsInstance(adapter.execute_image_to_png(make_intent(".webp"), self.work), SuccessObservation)
            self.assertGreater(decoder.call_count, 0)

    def test_webp_container_and_frame_validation_precedes_native_open(self):
        image = image_bytes("WEBP")
        chunks = image[12:]
        canvas = b"\0" * 4 + (14).to_bytes(3, "little") + (8).to_bytes(3, "little")
        wrong_canvas = canvas[:4] + (15).to_bytes(3, "little") + canvas[7:]
        vp8_size, = struct.unpack_from("<I", chunks, 4)
        frame = chunks[8:8 + vp8_size]
        bad_frame = frame[:6] + b"\0\0" + frame[8:]
        source = self.work / "source.webp"
        for label, data in (
            ("RIFF length", image[:4] + b"\0" * 4 + image[8:]),
            ("chunk length", webp_riff(chunks[:4] + b"\xff" * 4 + chunks[8:])),
            ("nonzero padding", webp_riff(webp_chunk(b"VP8 ", b"x")[:-1] + b"\x01")),
            ("duplicate frame", webp_riff(chunks + chunks)),
            ("canvas/frame mismatch", webp_riff(webp_chunk(b"VP8X", wrong_canvas) + chunks)),
            ("invalid frame width", webp_riff(webp_chunk(b"VP8 ", bad_frame))),
            ("unsupported metadata", webp_riff(webp_chunk(b"VP8X", canvas) + chunks + webp_chunk(b"EXIF", b"x"))),
            ("animation", image_bytes("WEBP", animated=True)),
        ):
            with self.subTest(label=label), patch.object(
                _webp, "WebPAnimDecoder", wraps=_webp.WebPAnimDecoder,
            ) as decoder:
                source.write_bytes(data)
                port = Mock(spec=ImageModulePort)
                self.assert_failure(adapter.execute_image_to_png(make_intent(".webp"), self.work, port=port),
                                    ErrorCode.INVALID_INPUT)
                decoder.assert_not_called()
                port.convert.assert_not_called()
        self.assert_stage_clean()

    def test_webp_accepts_lossless_frames_and_matching_static_alpha_canvas(self):
        for lossless in (False, True):
            with self.subTest(lossless=lossless), BytesIO() as buffer:
                with Image.new("RGBA", (15, 9), (10, 20, 30, 99)) as image:
                    image.save(buffer, "WEBP", lossless=lossless)
                (self.work / "source.webp").write_bytes(buffer.getvalue())
                result = adapter.execute_image_to_png(make_intent(".webp"), self.work)
                self.assertIsInstance(result, SuccessObservation)
                with Image.open(self.target) as image:
                    self.assertEqual((image.size, image.getpixel((0, 0))[3]), ((15, 9), 99))
                self.target.unlink()

    def test_strict_png_structure_rejects_bad_input_and_staged_output(self):
        png = self.input_bytes
        ihdr, idat, iend = png[8:33], png[33:-12], png[-12:]
        data = idat[8:-4]
        first, second = data[:len(data) // 2], data[len(data) // 2:]
        bad_crc = ihdr[:-1] + bytes([ihdr[-1] ^ 1])
        samples = (
            ("duplicate IHDR", ihdr + idat + ihdr + iend),
            ("IHDR not first", png_chunk(b"eXIf", b"II*\0\x08\0\0\0") + ihdr + idat + iend),
            ("oversized IHDR", png_chunk(b"IHDR", ihdr[8:-4] + b"\0") + idat + iend),
            ("invalid color depth", png_chunk(b"IHDR", ihdr[8:16] + b"\x03" + ihdr[17:-4]) + idat + iend),
            ("unknown critical before IDAT", ihdr + png_chunk(b"ABCD", b"x") + idat + iend),
            ("unknown critical after IDAT", ihdr + idat + png_chunk(b"ABCD", b"x") + iend),
            ("bad CRC", bad_crc + idat + iend),
            ("invalid PLTE", ihdr + png_chunk(b"PLTE", b"x") + idat + iend),
            ("late PLTE", ihdr + idat + png_chunk(b"PLTE", b"abc") + iend),
            ("nonconsecutive IDAT", ihdr + png_chunk(b"IDAT", first) + png_chunk(b"pHYs", b"\0" * 9)
             + png_chunk(b"IDAT", second) + iend),
            ("missing IDAT", ihdr + iend),
            ("chunk length", ihdr + b"\xff" * 4 + idat[4:] + iend),
            ("extra compressed bytes", ihdr + png_chunk(b"IDAT", data + b"tail") + iend),
            ("second zlib stream", ihdr + png_chunk(b"IDAT", data + zlib.compress(b"x")) + iend),
            ("incomplete zlib stream", ihdr + png_chunk(b"IDAT", data[:-2]) + iend),
            ("too many scanline bytes", ihdr + png_chunk(b"IDAT", zlib.compress(bytes(415))) + iend),
            ("duplicate IEND", ihdr + idat + iend + iend),
            ("trailing bytes", ihdr + idat + iend + b"tail"),
        )
        for label, body in samples:
            with self.subTest(label=label):
                invalid = png[:8] + body
                self.source.write_bytes(invalid)
                port = Mock(spec=ImageModulePort)
                with self.subTest(boundary="input"):
                    self.assert_failure(adapter.execute_image_to_png(make_intent(), self.work, port=port),
                                        ErrorCode.INVALID_INPUT)
                    port.convert.assert_not_called()
                self.source.write_bytes(png)
                port.convert.side_effect = lambda source, target, fmt: target.write_bytes(invalid)
                with self.subTest(boundary="output"):
                    self.assert_failure(adapter.execute_image_to_png(make_intent(), self.work, port=port),
                                        ErrorCode.INVALID_OUTPUT)
                    self.assertFalse(self.target.exists())
                    self.assert_stage_clean()
        self.assertEqual(self.source.read_bytes(), png)

    def test_png_accepts_a_contiguous_split_idat_stream(self):
        png = self.input_bytes
        payload = png[41:-16]
        middle = len(payload) // 2
        self.source.write_bytes(png[:33] + png_chunk(b"IDAT", payload[:middle])
                                + png_chunk(b"IDAT", payload[middle:]) + png[-12:])
        self.assertIsInstance(adapter.execute_image_to_png(make_intent(), self.work), SuccessObservation)

    def test_compressed_png_metadata_and_unsupported_jpeg_metadata_never_open(self):
        png = self.input_bytes
        jpeg = image_bytes("JPEG")
        for suffix, data in (
            (".png", png[:33] + png_chunk(b"zTXt", b"key\0\0" + zlib.compress(b"text")) + png[33:]),
            (".jpg", jpeg[:2] + b"\xff\xe2\x00\x0eICC_PROFILE\0" + jpeg[2:]),
        ):
            with self.subTest(suffix=suffix), patch.object(adapter.Image, "open", wraps=Image.open) as opener:
                (self.work / ("source" + suffix)).write_bytes(data)
                port = Mock(spec=ImageModulePort)
                self.assert_failure(adapter.execute_image_to_png(make_intent(suffix), self.work, port=port),
                                    ErrorCode.INVALID_INPUT)
                opener.assert_not_called()
                port.convert.assert_not_called()

    def test_jpeg_dimensions_and_exif_budget_are_checked_before_pillow(self):
        source = self.work / "source.jpeg"
        source.write_bytes(image_bytes("JPEG", orientation=6))
        for limit, value in (("_MAX_EDGE", 14), ("_MAX_PIXELS", 134), ("_MAX_METADATA", 13)):
            with self.subTest(limit=limit), patch.object(adapter, limit, value, create=True), patch.object(
                adapter.Image, "open", wraps=Image.open,
            ) as opener:
                port = Mock(spec=ImageModulePort)
                self.assert_failure(adapter.execute_image_to_png(make_intent(".jpeg"), self.work, port=port),
                                    ErrorCode.INVALID_INPUT)
                opener.assert_not_called()
                port.convert.assert_not_called()

    def test_postpublication_cleanup_and_rollback_failures_return_closed_errors(self):
        self.source.write_bytes(self.input_bytes)
        unlink = Path.unlink

        def fail_cleanup(path, **kwargs):
            self.assertTrue(self.target.exists())
            self.assertTrue(Path(path).is_dir())
            raise OSError("private-detail: simulated stage cleanup failure")

        for unlink_fails in (False, True):
            def rollback(path, *args, **kwargs):
                if path == self.target and unlink_fails:
                    raise OSError("private-detail: simulated rollback failure")
                return unlink(path, *args, **kwargs)

            with self.subTest(unlink_fails=unlink_fails), patch.object(
                TemporaryDirectory, "_rmtree", side_effect=fail_cleanup,
            ), patch.object(Path, "unlink", rollback):
                result = adapter.execute_image_to_png(make_intent(), self.work)
                self.assert_failure(result, ErrorCode.INVALID_OUTPUT)
                self.assertEqual(self.target.exists(), unlink_fails)
            stage, = self.work.glob(".unfold-png-*")
            (stage / "converted.png").unlink()
            stage.rmdir()
        with Image.open(self.target) as output:
            self.assertEqual(output.format, "PNG")
            output.load()
        self.assertEqual(self.source.read_bytes(), self.input_bytes)
