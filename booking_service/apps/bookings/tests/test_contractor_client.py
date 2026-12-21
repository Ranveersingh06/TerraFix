import httpx
import pytest
from django.conf import settings
from rest_framework.test import APIClient

from apps.bookings.clients.contractor_client import ContractorClient
from apps.bookings.exceptions import ContractorNotAvailableError


def test_find_available_contractors_sends_service_token_and_params():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["token"] = request.headers.get("X-Service-Token")
        return httpx.Response(
            200,
            json=[{"id": 7, "name": "Top Rated", "city": "Indore"}],
        )

    client = ContractorClient(
        base_url="http://contractor.local",
        service_token="secret-service-token",
        transport=httpx.MockTransport(handler),
    )
    results = client.find_available_contractors(city="Indore", service_type="LAWN_MOWING")

    assert results == [{"id": 7, "name": "Top Rated", "city": "Indore"}]
    assert captured["token"] == "secret-service-token"
    assert "city=Indore" in captured["url"]
    assert "service_type=LAWN_MOWING" in captured["url"]


def test_find_available_contractors_handles_http_error_and_timeout():
    def error_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"detail": "Service unavailable"})

    failing_client = ContractorClient(
        base_url="http://contractor.local",
        service_token="secret",
        transport=httpx.MockTransport(error_handler),
    )
    with pytest.raises(ContractorNotAvailableError):
        failing_client.find_available_contractors(city="Indore", service_type="LAWN_MOWING")

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    timeout_client = ContractorClient(
        base_url="http://contractor.local",
        service_token="secret",
        transport=httpx.MockTransport(timeout_handler),
    )
    with pytest.raises(ContractorNotAvailableError):
        timeout_client.find_available_contractors(city="Indore", service_type="LAWN_MOWING")


def test_update_contractor_availability_sends_patch_and_handles_failure():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["path"] = request.url.path
        captured["token"] = request.headers.get("X-Service-Token")
        captured["body"] = request.read().decode()
        return httpx.Response(200, json={"id": 7, "is_available": False})

    client = ContractorClient(
        base_url="http://contractor.local",
        service_token="secret-service-token",
        transport=httpx.MockTransport(handler),
    )
    result = client.update_contractor_availability(contractor_id=7, is_available=False)

    assert result == {"id": 7, "is_available": False}
    assert captured["method"] == "PATCH"
    assert captured["path"] == "/api/v1/contractors/7/availability/"
    assert captured["token"] == "secret-service-token"
    assert '"is_available":false' in captured["body"].replace(" ", "")

    def broken_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    broken_client = ContractorClient(
        base_url="http://contractor.local",
        service_token="secret",
        transport=httpx.MockTransport(broken_handler),
    )
    with pytest.raises(ContractorNotAvailableError):
        broken_client.update_contractor_availability(contractor_id=7, is_available=False)


def test_contractor_client_defaults_to_django_settings():
    client = ContractorClient()
    assert client.base_url == settings.CONTRACTOR_SERVICE_URL.rstrip("/")
    assert client.service_token == settings.INTERNAL_SERVICE_TOKEN
    assert client.timeout == 5.0


@pytest.mark.django_db
def test_booking_service_auth_register_login_and_refresh():
    client = APIClient()

    reg = client.post(
        "/api/v1/auth/register/",
        data={
            "username": "booking_user",
            "email": "booking_user@example.com",
            "password": "StrongPassword123!",
        },
        format="json",
    )
    assert reg.status_code == 201
    assert "access" in reg.data

    login = client.post(
        "/api/v1/auth/login/",
        data={"username": "booking_user", "password": "StrongPassword123!"},
        format="json",
    )
    assert login.status_code == 200
    assert "refresh" in login.data

    refresh = client.post(
        "/api/v1/auth/refresh/",
        data={"refresh": login.data["refresh"]},
        format="json",
    )
    assert refresh.status_code == 200

    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.data['access']}")
    res = client.get("/api/v1/bookings/")
    assert res.status_code == 200
