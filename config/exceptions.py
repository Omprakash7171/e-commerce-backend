"""
Custom exception handler for consistent API error responses.
"""
import logging

from django.core.exceptions import PermissionDenied
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger("apps")


def custom_exception_handler(exc: Exception, context: dict) -> Response | None:
    """
    Custom exception handler that returns consistent error format.

    Error format:
    {
        "success": False,
        "error": {
            "code": "error_code",
            "message": "Human readable message",
            "details": {}  # optional, for validation errors
        }
    }
    """
    response = exception_handler(exc, context)

    if response is not None:
        error_data = {
            "success": False,
            "error": {
                "code": _get_error_code(exc, response),
                "message": _get_error_message(exc, response),
            },
        }

        # Add details for validation errors
        if isinstance(exc, exceptions.ValidationError):
            error_data["error"]["details"] = response.data

        response.data = error_data
    else:
        # Handle unexpected exceptions
        if isinstance(exc, Http404):
            response = Response(
                {
                    "success": False,
                    "error": {
                        "code": "not_found",
                        "message": "The requested resource was not found.",
                    },
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        elif isinstance(exc, PermissionDenied):
            response = Response(
                {
                    "success": False,
                    "error": {
                        "code": "permission_denied",
                        "message": "You do not have permission to perform this action.",
                    },
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        else:
            logger.exception("Unhandled exception: %s", exc)
            response = Response(
                {
                    "success": False,
                    "error": {
                        "code": "server_error",
                        "message": "An unexpected error occurred. Please try again later.",
                    },
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    return response


def _get_error_code(exc: Exception, response: Response) -> str:
    """Extract or generate an error code from the exception."""
    if hasattr(exc, "detail") and isinstance(exc.detail, dict):
        return list(exc.detail.keys())[0] if exc.detail else "validation_error"
    if isinstance(exc, exceptions.AuthenticationFailed):
        return "authentication_failed"
    if isinstance(exc, exceptions.NotAuthenticated):
        return "not_authenticated"
    if isinstance(exc, exceptions.PermissionDenied):
        return "permission_denied"
    if isinstance(exc, exceptions.NotFound):
        return "not_found"
    if isinstance(exc, exceptions.MethodNotAllowed):
        return "method_not_allowed"
    if isinstance(exc, exceptions.Throttled):
        return "throttled"
    if isinstance(exc, exceptions.ValidationError):
        return "validation_error"
    return f"error_{response.status_code}"


def _get_error_message(exc: Exception, response: Response) -> str:
    """Extract or generate a human-readable error message."""
    if isinstance(exc, exceptions.ValidationError):
        if isinstance(exc.detail, dict):
            first_key = list(exc.detail.keys())[0]
            errors = exc.detail[first_key]
            if isinstance(errors, list) and errors:
                return str(errors[0])
        return str(exc.detail)
    if isinstance(exc, exceptions.Throttled):
        return f"Rate limited. Try again in {exc.wait:.0f} seconds."
    if hasattr(exc, "detail"):
        return str(exc.detail)
    return "An unexpected error occurred."
