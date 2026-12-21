from decimal import Decimal

import pytest
from django.conf import settings
from rest_framework.test import APIClient

from apps.contractors.models import Contractor


@pytest.mark.django_db
def test_register_login_and_refresh_jwt_tokens():
    client = APIClient()

    register_res = client.post(
        "/api/v1/auth/register/",
        data={
            "username": "ranveer_api",
            "email": "ranveer_api@example.com",
            "password": "StrongPassword123!",
        },
        format="json",
    )
    assert register_res.status_code == 201
    assert "access" in register_res.data
    assert "refresh" in register_res.data

    login_res = client.post(
        "/api/v1/auth/login/",
        data={"username": "ranveer_api", "password": "StrongPassword123!"},
        format="json",
    )
    assert login_res.status_code == 200
    assert "access" in login_res.data
    assert "refresh" in login_res.data

    refresh_res = client.post(
        "/api/v1/auth/refresh/",
        data={"refresh": login_res.data["refresh"]},
        format="json",
    )
    assert refresh_res.status_code == 200
    assert "access" in refresh_res.data

    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh_res.data['access']}")
    protected_res = client.get("/api/v1/contractors/")
    assert protected_res.status_code == 200


@pytest.mark.django_db
def test_available_contractors_lookup_and_service_token_auth():
    c_low = Contractor.objects.create(
        name="Lower Rated",
        email="low@example.com",
        phone="9000000001",
        city="Indore",
        zip_code="452001",
        service_type=Contractor.ServiceType.LAWN_MOWING,
        rating=Decimal("4.2"),
    )
    c_high = Contractor.objects.create(
        name="Top Rated",
        email="top@example.com",
        phone="9000000002",
        city="Indore",
        zip_code="452001",
        service_type=Contractor.ServiceType.LAWN_MOWING,
        rating=Decimal("4.9"),
    )
    Contractor.objects.create(
        name="Busy Contractor",
        email="busy@example.com",
        phone="9000000003",
        city="Indore",
        zip_code="452001",
        service_type=Contractor.ServiceType.LAWN_MOWING,
        is_available=False,
    )
    Contractor.objects.create(
        name="Other City",
        email="othercity@example.com",
        phone="9000000004",
        city="Bhopal",
        zip_code="462001",
        service_type=Contractor.ServiceType.LAWN_MOWING,
    )
    Contractor.objects.create(
        name="Other Service",
        email="otherservice@example.com",
        phone="9000000005",
        city="Indore",
        zip_code="452001",
        service_type=Contractor.ServiceType.SNOW_REMOVAL,
    )

    client = APIClient()
    unauth = client.get("/api/v1/contractors/available/?city=indore&service_type=LAWN_MOWING")
    assert unauth.status_code == 401

    bad_token = client.get(
        "/api/v1/contractors/available/?city=indore&service_type=LAWN_MOWING",
        HTTP_X_SERVICE_TOKEN="wrong-token",
    )
    assert bad_token.status_code == 401

    # Service token must not grant access to standard public CRUD endpoints.
    crud_with_service_token = client.get(
        "/api/v1/contractors/",
        HTTP_X_SERVICE_TOKEN=settings.INTERNAL_SERVICE_TOKEN,
    )
    assert crud_with_service_token.status_code == 401

    res = client.get(
        "/api/v1/contractors/available/?city=indore&service_type=LAWN_MOWING",
        HTTP_X_SERVICE_TOKEN=settings.INTERNAL_SERVICE_TOKEN,
    )
    assert res.status_code == 200
    assert [item["id"] for item in res.data] == [c_high.pk, c_low.pk]

    missing_params = client.get(
        "/api/v1/contractors/available/?city=indore",
        HTTP_X_SERVICE_TOKEN=settings.INTERNAL_SERVICE_TOKEN,
    )
    assert missing_params.status_code == 400


@pytest.mark.django_db
def test_update_contractor_availability_via_service_token(contractor_data):
    contractor = Contractor.objects.create(**contractor_data)
    client = APIClient()

    res = client.patch(
        f"/api/v1/contractors/{contractor.pk}/availability/",
        data={"is_available": False},
        format="json",
        HTTP_X_SERVICE_TOKEN=settings.INTERNAL_SERVICE_TOKEN,
    )
    assert res.status_code == 200
    assert res.data["is_available"] is False

    contractor.refresh_from_db()
    assert contractor.is_available is False

    missing = client.patch(
        "/api/v1/contractors/99999/availability/",
        data={"is_available": True},
        format="json",
        HTTP_X_SERVICE_TOKEN=settings.INTERNAL_SERVICE_TOKEN,
    )
    assert missing.status_code == 404
