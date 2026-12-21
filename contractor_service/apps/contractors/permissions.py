import hmac

from django.conf import settings
from rest_framework.permissions import BasePermission


class HasServiceTokenOrIsAuthenticated(BasePermission):
    """Allow either an authenticated user JWT or a valid X-Service-Token header."""

    def has_permission(self, request, view):
        if request.user and request.user.is_authenticated:
            return True

        provided = request.headers.get("X-Service-Token", "")
        expected = getattr(settings, "INTERNAL_SERVICE_TOKEN", "")
        if not provided or not expected:
            return False

        return hmac.compare_digest(provided, expected)
