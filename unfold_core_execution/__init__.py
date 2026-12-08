"""Trusted-workspace reference adapter for the existing image-to-PNG port."""

import os
from pathlib import Path, PosixPath
import stat
import struct
from tempfile import TemporaryDirectory
import warnings
import zlib

from PIL import Image

from services.image_module import ImageModulePort, image_module
from services.image_tools import _open_regular_image_source, _validate_image_input_header
from services.upload_validation import validate_upload
from unfold_core import (
    ErrorCode,
    FailureObservation,
    OperationIntent,
    OperationObservation,
    SuccessObservation,
    _require_intent,
)


_MAX_INPUT_BYTES = 4 * 1024 * 1024
_MAX_OUTPUT_BYTES = 8 * 1024 * 1024
_MAX_PIXELS = 1_000_000
_MAX_EDGE = 2048
_MAX_METADATA = 64 * 1024
_INPUT_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
_PNG_DEPTHS = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}
_PNG_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def _check_dimensions(width: int, height: int) -> None:
    if not 1 <= width <= _MAX_EDGE or not 1 <= height <= _MAX_EDGE or width * height > _MAX_PIXELS:
        raise ValueError("Image dimensions outside the reference envelope")


def _preflight_webp(data: bytes) -> tuple[int, int]:
    if (len(data) < 20 or data[:4] != b"RIFF" or data[8:12] != b"WEBP"
            or struct.unpack_from("<I", data, 4)[0] != len(data) - 8):
        raise ValueError("Invalid WEBP container")
    chunks = []
    offset = 12
    while offset < len(data):
        if len(chunks) == 3 or len(data) - offset < 8:
            raise ValueError("Unsupported WEBP chunk layout")
        kind, length = struct.unpack_from("<4sI", data, offset)
        start = offset + 8
        end = start + length
        offset = end + length % 2
        if offset > len(data) or (length % 2 and data[end] != 0):
            raise ValueError("Invalid WEBP chunk length or padding")
        chunks.append((kind, memoryview(data)[start:end]))

    canvas = None
    flags = 0
    if chunks[0][0] == b"VP8X":
        _, extended = chunks.pop(0)
        if len(extended) != 10 or extended[0] & ~0x10 or any(extended[1:4]):
            raise ValueError("Unsupported WEBP features")
        flags = extended[0]
        canvas = (1 + int.from_bytes(extended[4:7], "little"), 1 + int.from_bytes(extended[7:10], "little"))
        _check_dimensions(*canvas)
    if not chunks or chunks[-1][0] not in (b"VP8 ", b"VP8L"):
        raise ValueError("Expected one WEBP image frame")
    kind, frame = chunks[-1]
    if kind == b"VP8 ":
        if len(frame) < 10 or frame[3:6] != b"\x9d\x01\x2a":
            raise ValueError("Invalid WEBP lossy frame header")
        tag = int.from_bytes(frame[:3], "little")
        if tag & 1 or ((tag >> 1) & 7) > 3 or not tag & 0x10 or not 0 < tag >> 5 <= len(frame) - 10:
            raise ValueError("Invalid WEBP key frame")
        width, height = struct.unpack_from("<HH", frame, 6)
        alpha = len(chunks) == 2 and chunks[0][0] == b"ALPH"
        if len(chunks) != 1 + alpha or alpha != bool(flags & 0x10):
            raise ValueError("Invalid WEBP alpha layout")
        if alpha:
            payload = chunks[0][1]
            # Reserved bits, preprocessing values above 1 and compression methods above 1.
            if len(payload) < 2 or payload[0] & 0xE2:
                raise ValueError("Invalid WEBP alpha header")
            if not payload[0] & 3 and len(payload) != 1 + width * height:
                raise ValueError("Invalid WEBP alpha length")
    else:
        if len(chunks) != 1 or len(frame) < 6 or frame[0] != 0x2F:
            raise ValueError("Invalid WEBP lossless frame header")
        bits, = struct.unpack_from("<I", frame, 1)
        if bits >> 29 or (canvas is not None and bool(bits & (1 << 28)) != bool(flags & 0x10)):
            raise ValueError("Invalid WEBP lossless features")
        width, height = 1 + (bits & 0x3FFF), 1 + ((bits >> 14) & 0x3FFF)
    _check_dimensions(width, height)
    if canvas is not None and canvas != (width, height):
        raise ValueError("WEBP canvas and frame dimensions differ")
    return width, height


def _preflight_jpeg(data: bytes) -> tuple[int, int]:
    if not data.startswith(b"\xff\xd8"):
        raise ValueError("Invalid JPEG signature")
    offset = 2
    dimensions = None
    components = ()
    metadata = set()
    for _ in range(256):
        if data[offset:offset + 1] != b"\xff":
            break
        while offset < len(data) and data[offset] == 0xFF:
            offset += 1
        if len(data) - offset < 3:
            break
        marker, length = struct.unpack_from(">BH", data, offset)
        end = offset + 1 + length
        if length < 2 or end > len(data):
            raise ValueError("Invalid JPEG segment length")
        segment = memoryview(data)[offset + 3:end]
        offset = end
        if marker in (0xE0, 0xE1, 0xEE):
            if marker in metadata or not (
                (marker == 0xE0 and len(segment) == 14 and segment[:5] == b"JFIF\0" and not any(segment[-2:]))
                or (marker == 0xE1 and 14 <= len(segment) <= _MAX_METADATA and segment[:6] == b"Exif\0\0"
                    and segment[6:10] in (b"II*\0", b"MM\0*"))
                or (marker == 0xEE and len(segment) == 12 and segment[:5] == b"Adobe")
            ):
                raise ValueError("Unsupported JPEG metadata")
            metadata.add(marker)
        elif marker == 0xC0:
            if dimensions is not None or len(segment) < 6:
                raise ValueError("Invalid JPEG frame")
            precision, height, width, count = struct.unpack_from(">BHHB", segment)
            if precision != 8 or count not in (1, 3) or len(segment) != 6 + 3 * count:
                raise ValueError("Unsupported JPEG frame")
            _check_dimensions(width, height)
            components = tuple(segment[6::3])
            if len(set(components)) != count:
                raise ValueError("Invalid JPEG components")
            dimensions = (width, height)
        elif marker == 0xDA:
            if (dimensions is None or len(segment) != 4 + 2 * len(components)
                    or segment[0] != len(components) or set(segment[1:-3:2]) != set(components)
                    or segment[-3:] != b"\x00\x3f\x00"):
                raise ValueError("Unsupported JPEG scan")
            # Permit only stuffed bytes, restart markers and a terminal EOI after the scan starts.
            while (offset := data.find(b"\xff", offset)) >= 0:
                while offset < len(data) and data[offset] == 0xFF:
                    offset += 1
                if offset == len(data):
                    break
                marker = data[offset]
                offset += 1
                if marker != 0 and not 0xD0 <= marker <= 0xD7:
                    if marker == 0xD9 and offset == len(data):
                        return dimensions
                    break
            raise ValueError("Invalid JPEG scan termination")
        elif marker not in (0xC4, 0xDB, 0xDD):
            raise ValueError("Unsupported JPEG segment")
    raise ValueError("Missing supported JPEG scan")


def _preflight_png(data: bytes) -> tuple[int, int]:
    if data[:8] != b"\x89PNG\r\n\x1a\n" or len(data) < 33 or data[8:16] != b"\0\0\0\x0dIHDR":
        raise ValueError("Expected a single first PNG IHDR")
    width, height, depth, color, compression, filter_method, interlace = struct.unpack_from(">IIBBBBB", data, 16)
    _check_dimensions(width, height)
    if depth not in _PNG_DEPTHS.get(color, ()) or compression or filter_method or interlace:
        raise ValueError("Unsupported PNG header")
    stride = 1 + (width * depth * _PNG_CHANNELS[color] + 7) // 8
    remaining = stride * height
    decoder = zlib.decompressobj()
    seen = set()
    palette = 0
    view = memoryview(data)
    offset = 8
    for _ in range(1024):
        if len(data) - offset < 12:
            break
        length, kind = struct.unpack_from(">I4s", data, offset)
        end = offset + 8 + length
        if end + 4 > len(data):
            raise ValueError("Invalid PNG chunk length")
        crc, = struct.unpack_from(">I", data, end)
        if zlib.crc32(view[offset + 4:end]) != crc:
            raise ValueError("Invalid PNG chunk checksum")
        payload = view[offset + 8:end]
        offset = end + 4
        if kind == b"IDAT":
            if color == 3 and not palette:
                raise ValueError("Invalid PNG IDAT sequence")
            decoded = decoder.decompress(payload, remaining + 1)
            if len(decoded) > remaining or decoder.unused_data or decoder.unconsumed_tail:
                raise ValueError("PNG scanline stream exceeds its bounds")
            if any(value > 4 for value in decoded[remaining % stride::stride]):
                raise ValueError("Invalid PNG scanline filter")
            remaining -= len(decoded)
        elif kind == b"IEND":
            if length or offset != len(data) or not decoder.eof or remaining:
                raise ValueError("Invalid PNG stream termination")
            return width, height
        else:
            if kind in seen or b"IDAT" in seen:
                raise ValueError("Invalid PNG chunk ordering")
            if kind == b"PLTE":
                palette, rest = divmod(length, 3)
                if (rest or not 1 <= palette <= 256 or color in (0, 4) or b"tRNS" in seen
                        or (color == 3 and palette > 1 << depth)):
                    raise ValueError("Invalid PNG palette")
            elif kind == b"tRNS":
                valid = ((color == 3 and 1 <= length <= palette)
                         or (color == 0 and length == 2 and int.from_bytes(payload, "big") < 1 << depth)
                         or (color == 2 and length == 6 and all(v < 1 << depth for v in struct.unpack(">HHH", payload))))
                if not valid:
                    raise ValueError("Invalid PNG transparency")
            elif kind == b"eXIf":
                if not 8 <= length <= _MAX_METADATA or payload[:4] not in (b"II*\0", b"MM\0*"):
                    raise ValueError("Unsupported PNG EXIF metadata")
            elif kind != b"IHDR":
                raise ValueError("Unsupported PNG chunk")
        seen.add(kind)
    raise ValueError("Missing PNG end or too many chunks")


def _check_workspace(workspace: Path) -> None:
    if (type(workspace) is not PosixPath or not workspace.is_absolute()
            or workspace == workspace.parent or workspace.resolve(strict=True) != workspace):
        raise ValueError("Expected a canonical private workspace")
    info = workspace.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError("Expected an owner-only workspace")


def _verify_image(path: Path, expected_format: str, max_bytes: int) -> int:
    # Reject special files and aliases before opening. The existing V1 helper also pins a regular inode.
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid():
        raise ValueError("Expected an owned regular image file")
    with _open_regular_image_source(path) as stream, warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        size = os.fstat(stream.fileno()).st_size
        if not 0 < size <= max_bytes:
            raise ValueError("Image length outside the reference envelope")
        preflight = {"JPEG": _preflight_jpeg, "PNG": _preflight_png, "WEBP": _preflight_webp}[expected_format]
        data = stream.read(size)
        if len(data) != size:
            raise ValueError("Incomplete image file")
        dimensions = preflight(data)
        del data
        stream.seek(0)
        with Image.open(stream, formats=(expected_format,)) as image:
            if image.format != expected_format or image.size != dimensions:
                raise ValueError("Decoded image header differs from preflight")
            _validate_image_input_header(image)
            if expected_format != "PNG":
                image.load()
                return size
            image.verify()
        stream.seek(0)
        with Image.open(stream, formats=("PNG",)) as image:
            image.load()
        return size


def execute_image_to_png(
    intent: OperationIntent, workspace: Path, *, port: ImageModulePort = image_module,
) -> OperationObservation:
    """Read source<suffix> and publish converted.png only after validating the private stage."""
    _require_intent(intent)
    code = ErrorCode.INVALID_INPUT
    published = False
    try:
        _check_workspace(workspace)
        source = workspace / ("source" + intent.source_suffix)
        target = workspace / "converted.png"
        code = ErrorCode.INVALID_OUTPUT
        if os.path.lexists(target):
            return FailureObservation(intent, code=code)
        code = ErrorCode.INVALID_INPUT
        _verify_image(source, _INPUT_FORMATS[intent.source_suffix], _MAX_INPUT_BYTES)
        validate_upload(source, intent.source_suffix)

        code = ErrorCode.CONVERSION_FAILED
        with TemporaryDirectory(prefix=".unfold-png-", dir=workspace) as stage:
            staged = Path(stage) / "converted.png"
            port.convert(source, staged, "PNG")
            code = ErrorCode.INVALID_OUTPUT
            size = _verify_image(staged, "PNG", _MAX_OUTPUT_BYTES)
            success = SuccessObservation.from_trusted_validation(intent, verified_format="png", byte_length=size)
            # Link on the same filesystem. Unlike replace, this fails if the destination exists.
            os.link(staged, target, follow_symlinks=False)
            published = True
        return success
    except Exception:
        # Adapter errors are semantic observations; exception messages may contain paths or file data.
        if published:
            try:
                target.unlink()
            except OSError:
                pass
        return FailureObservation(intent, code=code)
