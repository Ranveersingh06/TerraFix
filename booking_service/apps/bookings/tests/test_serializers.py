from datetime import date, timedelta
from decimal import Decimal

import pytest

from apps.bookings.models import Booking, Customer, Property
from apps.bookings.serializers import (
    BookingReadSerializer,
    BookingStatusUpdateSerializer,
    BookingWriteSerializer,
    CustomerReadSerializer,
    CustomerWriteSerializer,
    PropertyWriteSerializer,
)


@pytest.mark.django_db
def test_customer_write_serializer_valid_and_phone_validation(customer_data):
    serializer = CustomerWriteSerializer(data=customer_data)
    assert serializer.is_valid(), serializer.errors

    bad_phone = {**customer_data, "phone": "98-abc-10"}
    invalid = CustomerWriteSerializer(data=bad_phone)
    assert not invalid.is_valid()
    assert "phone" in invalid.errors


@pytest.mark.django_db
def test_customer_read_serializer_exposes_expected_fields(created_customer):
    data = CustomerReadSerializer(created_customer).data
    assert set(data.keys()) == {"id", "name", "email", "phone", "created_at", "updated_at"}


@pytest.mark.django_db
def test_property_write_serializer_valid(created_customer):
    payload = {
        "customer": created_customer.pk,
        "address": "45 Vijay Nagar",
        "city": "Indore",
        "zip_code": "452010",
        "size": Property.PropertySize.LARGE,
        "property_type": Property.PropertyType.COMMERCIAL,
    }
    serializer = PropertyWriteSerializer(data=payload)
    assert serializer.is_valid(), serializer.errors


@pytest.mark.django_db
def test_booking_write_serializer_ignores_client_price_and_status(
    created_customer, created_property
):
    payload = {
        "customer": created_customer.pk,
        "property": created_property.pk,
        "service_type": Booking.ServiceType.LAWN_MOWING,
        "scheduled_date": (date.today() + timedelta(days=2)).isoformat(),
        "price": "1.00",
        "status": Booking.BookingStatus.COMPLETED,
    }
    serializer = BookingWriteSerializer(data=payload)
    assert serializer.is_valid(), serializer.errors
    assert "price" not in serializer.validated_data
    assert "status" not in serializer.validated_data


@pytest.mark.django_db
def test_booking_write_serializer_rejects_past_date(
    created_customer, created_property
):
    payload = {
        "customer": created_customer.pk,
        "property": created_property.pk,
        "service_type": Booking.ServiceType.LAWN_MOWING,
        "scheduled_date": (date.today() - timedelta(days=1)).isoformat(),
    }
    serializer = BookingWriteSerializer(data=payload)
    assert not serializer.is_valid()
    assert "scheduled_date" in serializer.errors


@pytest.mark.django_db
def test_booking_write_serializer_rejects_wrong_property_owner(created_property):
    other_customer = Customer.objects.create(
        name="Stranger",
        email="stranger@example.com",
        phone="9988776655",
    )
    payload = {
        "customer": other_customer.pk,
        "property": created_property.pk,
        "service_type": Booking.ServiceType.LAWN_MOWING,
        "scheduled_date": (date.today() + timedelta(days=2)).isoformat(),
    }
    serializer = BookingWriteSerializer(data=payload)
    assert not serializer.is_valid()
    assert "property" in serializer.errors


@pytest.mark.django_db
def test_booking_write_serializer_rejects_duplicate_active_but_allows_cancelled(
    created_customer, created_property
):
    scheduled = date.today() + timedelta(days=3)
    booking = Booking.objects.create(
        customer=created_customer,
        property=created_property,
        service_type=Booking.ServiceType.LAWN_MOWING,
        scheduled_date=scheduled,
        price=Decimal("75.00"),
    )

    payload = {
        "customer": created_customer.pk,
        "property": created_property.pk,
        "service_type": Booking.ServiceType.LAWN_MOWING,
        "scheduled_date": scheduled.isoformat(),
    }
    dup_serializer = BookingWriteSerializer(data=payload)
    assert not dup_serializer.is_valid()

    booking.status = Booking.BookingStatus.CANCELLED
    booking.save()

    rebook_serializer = BookingWriteSerializer(data=payload)
    assert rebook_serializer.is_valid(), rebook_serializer.errors


@pytest.mark.django_db
def test_booking_read_serializer_includes_nested_details(booking_data):
    booking = Booking.objects.create(**booking_data)
    data = BookingReadSerializer(booking).data

    assert data["customer_name"] == booking.customer.name
    assert data["property_address"] == booking.property.address
    assert data["property_city"] == booking.property.city
    assert data["price"] == "75.00"
    assert "status_history" in data


def test_booking_status_update_serializer_validates_choices():
    valid = BookingStatusUpdateSerializer(
        data={"status": Booking.BookingStatus.ASSIGNED}
    )
    assert valid.is_valid(), valid.errors

    invalid = BookingStatusUpdateSerializer(data={"status": "INVALID_STATE"})
    assert not invalid.is_valid()
    assert "status" in invalid.errors
