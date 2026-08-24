"""
Image upload view with validation.
"""
from rest_framework import permissions, status
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.image_service import ImageService


class ImageUploadView(APIView):
    """
    Generic image upload endpoint.

    - Validates file type and size
    - Returns the URL for the uploaded image
    - Can be used by any entity (product, store logo, avatar, etc.)
    """
    parser_classes = [MultiPartParser]
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        file = request.FILES.get("image")
        if not file:
            return Response(
                {"success": False, "error": {"code": "no_file", "message": "No image file provided."}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate
        try:
            ImageService.validate(file)
        except Exception as e:
            return Response(
                {"success": False, "error": {"code": "invalid_image", "message": str(e)}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Generate unique path
        upload_path = ImageService.generate_upload_path(
            instance=None,
            filename=file.name,
            folder="uploads",
        )

        # Save using default storage (local in dev, S3 in production)
        from django.core.files.storage import default_storage
        saved_path = default_storage.save(upload_path, file)
        file_url = default_storage.url(saved_path)

        return Response(
            {
                "success": True,
                "data": {
                    "url": file_url,
                    "path": saved_path,
                    "name": file.name,
                    "size": file.size,
                    "content_type": file.content_type,
                },
            },
            status=status.HTTP_201_CREATED,
        )
