"""AI-Maker photo preparation: in-memory files -> isolated downloadable ZIP.

Does not upload to AI-Maker/Drive and does not save uploaded photos on disk.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from pathlib import PurePath
import re
import unicodedata
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageOps, UnidentifiedImageError

SUPPORTED_SUFFIXES = {".heic", ".heif", ".jpg", ".jpeg", ".png"}
MAX_FILES = 100
MAX_SINGLE_FILE = 30 * 1024 * 1024
MAX_TOTAL_BYTES = 250 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 80_000_000

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
    HEIC_READY = True
except ImportError:
    HEIC_READY = False

@dataclass
class ConversionResult:
    zip_bytes: bytes
    zip_name: str
    folder: str
    success: list[tuple[str, str]]
    errors: list[tuple[str, str]]


def safe_student_id(value: str) -> str:
    value = unicodedata.normalize("NFKC", value.strip())
    value = re.sub(r"[^0-9A-Za-z_-]", "_", value)
    value = value.strip("._-")[:32]
    return value or "student"


def clean_name(filename: str) -> str:
    # No slash or path traversal from user-controlled filenames.
    name = str(filename).replace("\\", "/").split("/")[-1]
    stem = PurePath(name).stem
    stem = unicodedata.normalize("NFKC", stem)
    stem = re.sub(r"^IMG[_ -]+", "", stem, flags=re.I)
    stem = re.sub(r"[^\w.-]+", "_", stem, flags=re.UNICODE).strip("._-")[:70]
    return stem or "photo"


def unique_name(stem: str, used: set[str]) -> str:
    candidate = f"{stem}.jpg"
    index = 2
    while candidate.casefold() in used:
        candidate = f"{stem}_{index}.jpg"
        index += 1
    used.add(candidate.casefold())
    return candidate


def convert_bytes(name: str, contents: bytes) -> bytes:
    suffix = PurePath(name.lower()).suffix
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError("不支援的副檔名")
    if not contents:
        raise ValueError("檔案是空的")
    if len(contents) > MAX_SINGLE_FILE:
        raise ValueError("單張超過 30 MB")
    if suffix in {".heic", ".heif"} and not HEIC_READY:
        raise ValueError("伺服器未安裝 HEIC 解碼套件")
    try:
        with Image.open(BytesIO(contents)) as img:
            if img.format not in ({"HEIF", "HEIC"} if suffix in {".heic", ".heif"} else {"JPEG"} if suffix in {".jpg", ".jpeg"} else {"PNG"}):
                raise ValueError("副檔名與真實影像格式不符")
            # Keep dimensions and pixel locations; EXIF transpose handles phone orientation.
            corrected = ImageOps.exif_transpose(img)
            if corrected.mode in ("RGBA", "LA") or (corrected.mode == "P" and "transparency" in corrected.info):
                # JPEG has no transparency: flatten against white.
                rgba = corrected.convert("RGBA")
                rgb = Image.new("RGB", rgba.size, "white")
                rgb.paste(rgba, mask=rgba.getchannel("A"))
            else:
                rgb = corrected.convert("RGB")
            out = BytesIO()
            rgb.save(out, format="JPEG", quality=94, subsampling=0)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ValueError("圖片無法讀取、已損壞或尺寸過大") from exc


def package_photos(files: list[tuple[str, bytes]], student_id: str, *, now: datetime | None = None) -> ConversionResult:
    if not files:
        raise ValueError("請先選取照片")
    if len(files) > MAX_FILES:
        raise ValueError(f"每次最多 {MAX_FILES} 張照片")
    if sum(len(content) for _, content in files) > MAX_TOTAL_BYTES:
        raise ValueError("本次上傳總大小超過 250 MB")
    stamp = (now or datetime.now()).strftime("%Y%m%d_%H%M%S_%f")
    folder = f"{safe_student_id(student_id)}_{stamp}"
    successes: list[tuple[str, str]] = []
    errors: list[tuple[str, str]] = []
    used: set[str] = set()
    out = BytesIO()
    with ZipFile(out, mode="w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for name, raw in files:
            try:
                converted = convert_bytes(name, raw)
                filename = unique_name(clean_name(name), used)
                archive.writestr(f"{folder}/{filename}", converted)
                successes.append((name, filename))
            except (ValueError, OSError, MemoryError) as exc:
                errors.append((name, str(exc)))
        # Give the archive a folder even when no images succeeded.
        if not successes:
            archive.writestr(folder + "/", "")
    return ConversionResult(out.getvalue(), folder + ".zip", folder, successes, errors)
