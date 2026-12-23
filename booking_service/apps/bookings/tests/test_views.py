from datetime import date, timedelta
from unittest.mock import patch

import pytest
from rest_framework.test import APIClient

from apps.bookings import services
from apps.bookings.exceptions import ContractorNotAvailableError
from apps.bookings.models import Booking, Property


@pytest.mark.django_db
def test_unauthenticated_bookings_request_returns_401():
    client = APIClient()
    response = client.get("/api/v1/bookings/")
    assert response.status_code == 401


@pytest.mark.django_db
def test_create_customer_and_property_via_api(auth_client):
    cust_res = auth_client.post(
        "/api/v1/customers/",
        data={
            "name": "Priya Verma",
            "email": "priya@example.com",
            "phone": "9876501234",
        },
        format="json",
    )
    assert cust_res.status_code == 201
    customer_id = cust_res.data["id"]

    prop_res = auth_client.post(
        "/api/v1/properties/",
        data={
            "customer": customer_id,
            "address": "77 Palasia",
            "city": "Indore",
            "zip_code": "452001",
            "size": Property.PropertySize.LARGE,
            "property_type": Property.PropertyType.RESIDENTIAL,
        },
        format="json",
    )
    assert prop_res.status_code == 201
    assert prop_res.data["customer"] == customer_id


@pytest.mark.django_db
def test_create_booking_returns_201_with_server_price_and_history(
    auth_client, created_customer, created_property
):
    scheduled = (date.today() + timedelta(days=2)).isoformat()
    response = auth_client.post(
        "/api/v1/bookings/",
        data={
            "customer": created_customer.pk,
            "property": created_property.pk,
            "service_type": Booking.ServiceType.LAWN_MOWING,
            "scheduled_date": scheduled,
            "price": "1.00",
            "notes": "Call on arrival",
        },
        format="json",
    )

    assert response.status_code == 201
    assert response.data["status"] == Booking.BookingStatus.PENDING
    assert response.data["price"] == "75.00"
    assert response.data["customer_name"] == created_customer.name
    assert len(response.data["status_history"]) == 1
    assert response.data["status_history"][0]["to_status"] == Booking.BookingStatus.PENDING


@pytest.mark.django_db
def test_duplicate_active_booking_via_api_returns_400(
    auth_client, created_customer, created_property
):
    payload = {
        "customer": created_customer.pk,
        "property": created_property.pk,
        "service_type": Booking.ServiceType.SNOW_REMOVAL,
        "scheduled_date": (date.today() + timedelta(days=3)).isoformat(),
    }
    first = auth_client.post("/api/v1/bookings/", data=payload, format="json")
    assert first.status_code == 201

    second = auth_client.post("/api/v1/bookings/", data=payload, format="json")
    assert second.status_code == 400


@pytest.mark.django_db
def test_list_and_retrieve_bookings_and_404(
    auth_client, created_customer, created_property
):
    booking = services.create_booking(
        customer=created_customer,
        prop=created_property,
        service_type=Booking.ServiceType.LEAF_CLEANUP,
        scheduled_date=date.today() + timedelta(days=2),
    )

    list_res = auth_client.get("/api/v1/bookings/")
    assert list_res.status_code == 200
    assert list_res.data["count"] == 1
    assert len(list_res.data["results"]) == 1

    detail_res = auth_client.get(f"/api/v1/bookings/{booking.pk}/")
    assert detail_res.status_code == 200
    assert detail_res.data["id"] == booking.pk

    missing_res = auth_client.get("/api/v1/bookings/99999/")
    assert missing_res.status_code == 404


@pytest.mark.django_db
def test_update_booking_status_valid_and_invalid_transitions(
    auth_client, created_customer, created_property
):
    booking = services.create_booking(
        customer=created_customer,
        prop=created_property,
        service_type=Booking.ServiceType.YARD_CLEANUP,
        scheduled_date=date.today() + timedelta(days=4),
    )

    invalid_res = auth_client.patch(
        f"/api/v1/bookings/{booking.pk}/status/",
        data={"status": Booking.BookingStatus.COMPLETED},
        format="json",
    )
    assert invalid_res.status_code == 400

    valid_res = auth_client.patch(
        f"/api/v1/bookings/{booking.pk}/status/",
        data={"status": Booking.BookingStatus.ASSIGNED},
        format="json",
    )
    assert valid_res.status_code == 200
    assert valid_res.data["status"] == Booking.BookingStatus.ASSIGNED
    assert len(valid_res.data["status_history"]) == 2


@pytest.mark.django_db
def test_cancel_booking_and_rebook_via_api(
    auth_client, created_customer, created_property
):
    payload = {
        "customer": created_customer.pk,
        "property": created_property.pk,
        "service_type": Booking.ServiceType.LAWN_MOWING,
        "scheduled_date": (date.today() + timedelta(days=5)).isoformat(),
    }
    created = auth_client.post("/api/v1/bookings/", data=payload, format="json")
    booking_id = created.data["id"]

    cancel_res = auth_client.post(f"/api/v1/bookings/{booking_id}/cancel/")
    assert cancel_res.status_code == 200
    assert cancel_res.data["status"] == Booking.BookingStatus.CANCELLED

    rebooked = auth_client.post("/api/v1/bookings/", data=payload, format="json")
    assert rebooked.status_code == 201
    assert rebooked.data["id"] != booking_id


@pytest.mark.django_db
def test_customer_booking_history_endpoint(
    auth_client, created_customer, created_property
):
    services.create_booking(
        customer=created_customer,
        prop=created_property,
        service_type=Booking.ServiceType.LAWN_MOWING,
        scheduled_date=date.today() + timedelta(days=2),
    )

    res = auth_client.get(f"/api/v1/customers/{created_customer.pk}/bookings/")
    assert res.status_code == 200
    assert len(res.data) == 1

    missing = auth_client.get("/api/v1/customers/99999/bookings/")
    assert missing.status_code == 404


@pytest.mark.django_db
def test_assign_contractor_endpoint_success_and_unavailable(
    auth_client, created_customer, created_property
):
    booking = services.create_booking(
        customer=created_customer,
        prop=created_property,
        service_type=Booking.ServiceType.LAWN_MOWING,
        scheduled_date=date.today() + timedelta(days=4),
    )

    with patch("apps.bookings.services.ContractorClient") as mock_client_cls:
        instance = mock_client_cls.return_value
        instance.find_available_contractors.return_value = [{"id": 88, "name": "Pro"}]
        instance.update_contractor_availability.return_value = {
            "id": 88,
            "is_available": False,
        }

        res = auth_client.post(f"/api/v1/bookings/{booking.pk}/assign/")
        assert res.status_code == 200
        assert res.data["status"] == Booking.BookingStatus.ASSIGNED
        assert res.data["assigned_contractor_id"] == 88

    # Second assign attempt on already assigned booking returns 400
    second_res = auth_client.post(f"/api/v1/bookings/{booking.pk}/assign/")
    assert second_res.status_code == 400

    # New booking when no contractor is available returns 409
    booking2 = services.create_booking(
        customer=created_customer,
        prop=created_property,
        service_type=Booking.ServiceType.SNOW_REMOVAL,
        scheduled_date=date.today() + timedelta(days=5),
    )
    with patch("apps.bookings.services.ContractorClient") as mock_client_cls:
        mock_client_cls.return_value.find_available_contractors.side_effect = (
            ContractorNotAvailableError("No contractors available.")
        )
        no_contractor = auth_client.post(f"/api/v1/bookings/{booking2.pk}/assign/")
        assert no_contractor.status_code == 409


def test_booking_health_endpoint_and_json_logging():
    import json
    import logging
    from config.logging import JSONFormatter

    res = APIClient().get("/health/")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "service": "booking_service"}

    formatter = JSONFormatter(service_name="booking_service")
    record = logging.LogRecord("test", logging.INFO, __file__, 1, "hello world", (), None)
    parsed = json.loads(formatter.format(record))
    assert parsed["service"] == "booking_service"
    assert parsed["level"] == "INFO"
    assert parsed["message"] == "hello world"
