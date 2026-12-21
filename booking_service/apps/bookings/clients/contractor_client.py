import logging

import httpx
from django.conf import settings

from apps.bookings.exceptions import ContractorNotAvailableError

logger = logging.getLogger(__name__)


class ContractorClient:
    """HTTP client for calling contractor_service with timeouts and fallback handling."""

    def __init__(
        self,
        base_url: str | None = None,
        service_token: str | None = None,
        timeout: float = 5.0,
        transport: httpx.BaseTransport | None = None,
    ):
        resolved_url = base_url or settings.CONTRACTOR_SERVICE_URL
        self.base_url = resolved_url.rstrip("/")
        self.service_token = (
            service_token
            if service_token is not None
            else settings.INTERNAL_SERVICE_TOKEN
        )
        self.timeout = timeout
        self.transport = transport

    def _request(self, method: str, path: str, **kwargs):
        headers = kwargs.pop("headers", {})
        headers["X-Service-Token"] = self.service_token

        try:
            with httpx.Client(
                base_url=self.base_url,
                timeout=self.timeout,
                transport=self.transport,
            ) as client:
                response = client.request(method, path, headers=headers, **kwargs)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as exc:
            logger.warning("Contractor service request failed (%s %s): %s", method, path, exc)
            raise ContractorNotAvailableError(
                "Contractor service is unavailable or rejected the request."
            ) from exc

    def find_available_contractors(self, city: str, service_type: str) -> list[dict]:
        """Fetch active, available contractors matching city and service type."""
        return self._request(
            "GET",
            "/api/v1/contractors/available/",
            params={"city": city, "service_type": service_type},
        )

    def update_contractor_availability(
        self, contractor_id: int, is_available: bool
    ) -> dict:
        """Update a contractor's availability flag in contractor_service."""
        return self._request(
            "PATCH",
            f"/api/v1/contractors/{contractor_id}/availability/",
            json={"is_available": is_available},
        )
