import io
from uuid import UUID, uuid4

import httpx
from PIL import Image, ImageOps

from .config import Settings

MAX_PHOTO_BYTES = 8 * 1024 * 1024
MAX_PHOTO_PIXELS = 16_000_000
BUCKET = "reclaim-evidence"


def sanitize_image(raw: bytes) -> tuple[bytes, str, int, int]:
    if not raw or len(raw) > MAX_PHOTO_BYTES:
        raise ValueError("Image exceeds 8 MiB limit or is empty.")
    try:
        with Image.open(io.BytesIO(raw)) as img:
            fmt = (img.format or "").upper()
            if fmt not in ("JPEG", "PNG"):
                raise ValueError("Only JPEG and PNG images are accepted.")
            width, height = img.size
            if width <= 0 or height <= 0 or width * height > MAX_PHOTO_PIXELS:
                raise ValueError("Image dimensions exceed 16 megapixels.")
            clean = ImageOps.exif_transpose(img)
            out = io.BytesIO()
            if fmt == "PNG":
                mode = "RGBA" if clean.mode in ("RGBA", "LA", "P") else "RGB"
                stripped = Image.new(mode, clean.size)
                stripped.paste(clean.convert(mode))
                stripped.save(out, format="PNG", optimize=True)
                mime = "image/png"
            else:
                stripped = Image.new("RGB", clean.size)
                stripped.paste(clean.convert("RGB"))
                stripped.save(out, format="JPEG", quality=88, optimize=True)
                mime = "image/jpeg"
            return out.getvalue(), mime, clean.width, clean.height
    except ValueError:
        raise
    except Exception:
        raise ValueError("Malformed or unreadable image file.") from None


async def upload_private_photo(
    cfg: Settings,
    campus_id: UUID,
    report_id: UUID,
    clean_bytes: bytes,
    mime_type: str,
) -> str:
    if not cfg.storage_ready:
        raise RuntimeError("SUPABASE_SECRET_KEY is required for private storage uploads.")
    ext = "png" if mime_type == "image/png" else "jpg"
    object_key = f"{campus_id}/{report_id}/{uuid4()}.{ext}"
    async with httpx.AsyncClient(
        base_url=cfg.url,
        headers={"apikey": cfg.secret_key, "Authorization": f"Bearer {cfg.secret_key}"},
        timeout=20,
    ) as client:
        resp = await client.post(
            f"/storage/v1/object/{BUCKET}/{object_key}",
            content=clean_bytes,
            headers={"Content-Type": mime_type},
        )
        resp.raise_for_status()
    return object_key


def download_private_photo_sync(cfg: Settings, object_key: str) -> bytes:
    if not cfg.storage_ready:
        raise RuntimeError("SUPABASE_SECRET_KEY is required to read private storage.")
    with httpx.Client(
        base_url=cfg.url,
        headers={"apikey": cfg.secret_key, "Authorization": f"Bearer {cfg.secret_key}"},
        timeout=20,
    ) as client:
        resp = client.get(f"/storage/v1/object/{BUCKET}/{object_key}")
        resp.raise_for_status()
        return resp.content


async def create_signed_photo_url(cfg: Settings, object_key: str, expires_in: int = 60) -> str:
    if not cfg.storage_ready:
        raise RuntimeError("SUPABASE_SECRET_KEY is required to sign private storage URLs.")
    async with httpx.AsyncClient(
        base_url=cfg.url,
        headers={"apikey": cfg.secret_key, "Authorization": f"Bearer {cfg.secret_key}"},
        timeout=10,
    ) as client:
        resp = await client.post(
            f"/storage/v1/object/sign/{BUCKET}/{object_key}",
            json={"expiresIn": expires_in},
        )
        resp.raise_for_status()
        signed_path = resp.json()["signedURL"]
        if signed_path.startswith("http"):
            return signed_path
        if signed_path.startswith("/storage/v1"):
            return cfg.url + signed_path
        return f"{cfg.url}/storage/v1{signed_path}"
