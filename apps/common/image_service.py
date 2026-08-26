"""
Image upload and processing service.

Handles:
- File validation (type, size)
- Image resizing and compression
- S3 or local storage
"""
import os
import uuid

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from PIL import Image


class ImageService:
    """Service for handling image uploads with validation and processing."""

    ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
    MAX_SIZE_MB = 10
    MAX_SIZE_BYTES = MAX_SIZE_MB * 1024 * 1024

    # Image size presets
    PRESETS = {
        "thumbnail": (150, 150),
        "small": (400, 400),
        "medium": (800, 800),
        "large": (1200, 1200),
    }

    @classmethod
    def validate(cls, file: UploadedFile) -> None:
        """
        Validate an uploaded image file.
        Raises ValidationError if invalid.
        """
        from rest_framework.serializers import ValidationError

        # Check file size
        if file.size > cls.MAX_SIZE_BYTES:
            raise ValidationError(
                f"File too large. Maximum size is {cls.MAX_SIZE_MB}MB."
            )

        # Check content type
        if file.content_type not in cls.ALLOWED_TYPES:
            raise ValidationError(
                f"Invalid file type. Allowed: {', '.join(cls.ALLOWED_TYPES)}"
            )

        # Verify it's a valid image
        try:
            img = Image.open(file)
            img.verify()
        except Exception as err:
            raise ValidationError("Invalid image file.") from err

    @classmethod
    def generate_upload_path(cls, instance, filename: str, folder: str = "uploads") -> str:
        """
        Generate a unique upload path:
        uploads/products/2024/07/uuid-ext
        """
        ext = os.path.splitext(filename)[1].lower()
        unique_name = f"{uuid.uuid4().hex}{ext}"
        from django.utils import timezone
        now = timezone.now()
        return f"{folder}/{now.year}/{now.month:02d}/{unique_name}"

    @classmethod
    def get_or_create_resize(
        cls,
        image_field,
        preset: str = "medium",
    ) -> str | None:
        """
        Get a resized version of an image.
        In production, this would use django-imagekit or similar.
        For now, returns the original URL.
        """
        if image_field:
            return image_field.url
        return None

    @classmethod
    def delete_old_image(cls, old_image_path: str) -> None:
        """Delete an old image file when replacing."""
        if old_image_path:
            from django.core.files.storage import default_storage
            if default_storage.exists(old_image_path):
                default_storage.delete(old_image_path)
