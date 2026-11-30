"""Saving user-uploaded images: checks the bytes, not just the file name."""
import io
import os
import uuid

from fastapi import HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

from app.config import settings

UPLOAD_DIR = settings.UPLOAD_DIR
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Pillow format name -> extension the file is saved with.
ALLOWED_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


async def save_image_upload(file: UploadFile, prefix: str = "") -> dict:
    """
    Stores an uploaded JPEG/PNG/WEBP under /static/uploads and returns its URL.
    Rejects files over the size limit and anything whose content is not really such an image,
    whatever its name claims. The saved extension comes from the content.
    """
    content = await file.read(settings.MAX_UPLOAD_BYTES + 1)
    if len(content) > settings.MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"Ảnh quá lớn, tối đa {settings.MAX_UPLOAD_BYTES // (1024 * 1024)} MB")

    try:
        with Image.open(io.BytesIO(content)) as image:
            image_format = image.format
            image.verify()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        raise HTTPException(status_code=400, detail="File không phải ảnh hợp lệ. Chỉ hỗ trợ JPG, PNG, WEBP.")

    ext = ALLOWED_FORMATS.get(image_format)
    if not ext:
        raise HTTPException(status_code=400, detail="Chỉ hỗ trợ ảnh JPG, PNG, WEBP.")

    filename = f"{prefix}{uuid.uuid4().hex}{ext}"
    with open(os.path.join(UPLOAD_DIR, filename), "wb") as f:
        f.write(content)
    return {"success": True, "filename": filename, "url": f"/static/uploads/{filename}"}
