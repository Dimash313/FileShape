"""Trusted-workspace reference adapter for the existing image-to-PNG port."""

import os
from pathlib import Path, PosixPath
import stat
from tempfile import TemporaryDirectory
import warnings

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
_INPUT_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
_PNG_END = b"\x00\x00\x00\x00IEND\xaeB\x60\x82"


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
        if expected_format == "PNG":
            # Pillow's PNG verify stops at the IEND header. Require the complete terminal chunk.
            if size < len(_PNG_END):
                raise ValueError("Incomplete PNG")
            stream.seek(-len(_PNG_END), os.SEEK_END)
            if stream.read() != _PNG_END:
                raise ValueError("Incomplete PNG")
            stream.seek(0)
        with Image.open(stream, formats=(expected_format,)) as image:
            width, height = image.size
            if (image.format != expected_format or not 1 <= width <= _MAX_EDGE
                    or not 1 <= height <= _MAX_EDGE or width * height > _MAX_PIXELS):
                raise ValueError("Image format or dimensions outside the reference envelope")
            _validate_image_input_header(image)
            if expected_format != "PNG":
                image.load()
                return size
            image.verify()
        if stream.tell() != size - 4:
            raise ValueError("Unexpected data after the PNG end chunk")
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
