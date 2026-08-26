"""
Security middleware for production hardening.

Adds security headers, rate limiting, and request validation.
"""
import logging
import time

from django.conf import settings
from django.http import HttpResponse
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger("apps")


class SecurityHeadersMiddleware(MiddlewareMixin):
    """
    Adds security headers to all responses.
    """

    def process_response(self, request, response):
        # HSTS (HTTP Strict Transport Security)
        response["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains; preload"
        )

        # Prevent MIME type sniffing
        response["X-Content-Type-Options"] = "nosniff"

        # Clickjacking protection
        response["X-Frame-Options"] = "DENY"

        # XSS protection
        response["X-XSS-Protection"] = "1; mode=block"

        # Content Security Policy
        response["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: https:; "
            "font-src 'self'; "
            "connect-src 'self'; "
            "frame-ancestors 'none';"
        )

        # Referrer policy
        response["Referrer-Policy"] = "strict-origin-when-cross-origin"

        # Permissions policy
        response["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=(), "
            "payment=(self)"
        )

        return response


class RequestLoggingMiddleware(MiddlewareMixin):
    """
    Logs slow requests and suspicious activity.
    """

    SLOW_REQUEST_THRESHOLD = 5  # seconds

    def process_request(self, request):
        request._start_time = time.time()

    def process_response(self, request, response):
        if hasattr(request, "_start_time"):
            duration = time.time() - request._start_time

            # Log slow requests
            if duration > self.SLOW_REQUEST_THRESHOLD:
                logger.warning(
                    "Slow request: %s %s took %.2fs (status: %d)",
                    request.method,
                    request.path,
                    duration,
                    response.status_code,
                )

            # Log 5xx errors
            if response.status_code >= 500:
                logger.error(
                    "Server error: %s %s returned %d",
                    request.method,
                    request.path,
                    response.status_code,
                )

        return response


class RateLimitMiddleware(MiddlewareMixin):
    """
    Simple in-memory rate limiter.
    For production, use django-ratelimit or Redis-based solution.
    """

    # In-memory store (use Redis in production)
    _requests = {}

    def process_request(self, request):
        # Skip rate limiting for non-API paths
        if not request.path.startswith("/api/"):
            return None

        # Get client IP
        ip = self._get_client_ip(request)
        now = time.time()
        window = 60  # 1 minute window

        # Clean old entries
        if ip in self._requests:
            self._requests[ip] = [
                t for t in self._requests[ip] if now - t < window
            ]
        else:
            self._requests[ip] = []

        # Check rate limit
        if len(self._requests[ip]) >= settings.REST_FRAMEWORK.get(
            "DEFAULT_THROTTLE_RATES", {}
        ).get("anon", "100/hour").split("/")[0]:
            return HttpResponse(
                '{"success": false, "error": {"code": "throttled", "message": "Rate limit exceeded. Try again later."}}',
                status=429,
                content_type="application/json",
            )

        self._requests[ip].append(now)
        return None

    def _get_client_ip(self, request):
        x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
        if x_forwarded_for:
            return x_forwarded_for.split(",")[0].strip()
        return request.META.get("REMOTE_ADDR", "0.0.0.0")  # noqa: S104


class HealthCheckMiddleware(MiddlewareMixin):
    """
    Lightweight health check endpoint for load balancers.
    Returns 200 OK without hitting the database.
    """

    HEALTH_PATHS = ("/health/", "/healthz/", "/readiness/")

    def process_request(self, request):
        if request.path in self.HEALTH_PATHS:
            return HttpResponse(
                '{"status": "healthy"}',
                status=200,
                content_type="application/json",
            )
        return None
