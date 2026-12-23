import pytest
from rest_framework.test import APIClient
from apps.contractors.models import Contractor


@pytest.fixture
def created_contractor(contractor_data):
    return Contractor.objects.create(**contractor_data)


@pytest.mark.django_db
def test_get_contractors_list_returns_200(auth_client):
    response = auth_client.get("/api/v1/contractors/")
    assert response.status_code == 200


@pytest.mark.django_db
def test_post_creates_contractor_returns_201(auth_client, contractor_data):
    response = auth_client.post(
        "/api/v1/contractors/",
        data=contractor_data,
        format="json"
    )
    assert response.status_code == 201
    assert response.data["name"] == contractor_data["name"]
    assert response.data["email"] == contractor_data["email"]


@pytest.mark.django_db
def test_post_invalid_data_returns_400(auth_client, contractor_data):
    contractor_data["email"] = "notanemail"
    response = auth_client.post(
        "/api/v1/contractors/",
        data=contractor_data,
        format="json"
    )
    assert response.status_code == 400
    assert "email" in response.data


@pytest.mark.django_db
def test_unauthenticated_request_returns_401():
    client = APIClient()
    response = client.get("/api/v1/contractors/")
    assert response.status_code == 401


@pytest.mark.django_db
def test_get_single_contractor_returns_200(auth_client, created_contractor):
    response = auth_client.get(f"/api/v1/contractors/{created_contractor.pk}/")
    assert response.status_code == 200
    assert response.data["name"] == created_contractor.name
    assert response.data["email"] == created_contractor.email


@pytest.mark.django_db
def test_patch_updates_contractor_returns_200(auth_client, created_contractor):
    response = auth_client.patch(
        f"/api/v1/contractors/{created_contractor.pk}/",
        data={"city": "Bhopal"},
        format="json"
    )
    assert response.status_code == 200
    assert response.data["city"] == "Bhopal"
    assert "id" in response.data
    assert "is_verified" in response.data
    created_contractor.refresh_from_db()
    assert created_contractor.city == "Bhopal"


@pytest.mark.django_db
def test_put_updates_contractor_returns_200(auth_client, created_contractor, contractor_data):
    updated_data = {
        **contractor_data,
        "city": "Mumbai",
        "phone": "9999999999",
    }
    response = auth_client.put(
        f"/api/v1/contractors/{created_contractor.pk}/",
        data=updated_data,
        format="json"
    )
    assert response.status_code == 200
    assert response.data["city"] == "Mumbai"
    assert response.data["phone"] == "9999999999"
    created_contractor.refresh_from_db()
    assert created_contractor.city == "Mumbai"
    assert created_contractor.phone == "9999999999"


@pytest.mark.django_db
def test_delete_contractor_returns_204(auth_client, created_contractor):
    response = auth_client.delete(f"/api/v1/contractors/{created_contractor.pk}/")
    assert response.status_code == 204
    assert not Contractor.objects.filter(pk=created_contractor.pk).exists()


@pytest.mark.django_db
def test_get_nonexistent_contractor_returns_404(auth_client):
    response = auth_client.get("/api/v1/contractors/99999/")
    assert response.status_code == 404


def test_contractor_health_endpoint_and_json_logging():
    import json
    import logging
    from config.logging import JSONFormatter

    res = APIClient().get("/health/")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "service": "contractor_service"}

    formatter = JSONFormatter(service_name="contractor_service")
    record = logging.LogRecord("test", logging.WARNING, __file__, 1, "check log", (), None)
    parsed = json.loads(formatter.format(record))
    assert parsed["service"] == "contractor_service"
    assert parsed["level"] == "WARNING"
    assert parsed["message"] == "check log"