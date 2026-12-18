from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from apps.bookings.models import Booking, BookingStatusHistory, Customer, Property


@pytest.mark.django_db
def test_customer_created_successfully(customer_data):
    customer = Customer.objects.create(**customer_data)

    assert customer.pk is not None
    assert customer.name == customer_data["name"]
    assert customer.email == customer_data["email"]
    assert customer.phone == customer_data["phone"]
    assert str(customer) == customer_data["name"]


@pytest.mark.django_db
def test_customer_unique_email(customer_data):
    Customer.objects.create(**customer_data)

    with pytest.raises(IntegrityError):
        Customer.objects.create(**customer_data)


@pytest.mark.django_db
def test_customer_required_fields_cannot_be_empty():
    customer = Customer(name="", email="", phone="")

    with pytest.raises(ValidationError):
        customer.full_clean()


@pytest.mark.django_db
def test_property_created_successfully(property_data, created_customer):
    prop = Property.objects.create(**property_data)

    assert prop.pk is not None
    assert prop.customer == created_customer
    assert prop.city == "Indore"
    assert prop.zip_code == "452001"
    assert prop.size == Property.PropertySize.MEDIUM
    assert prop.property_type == Property.PropertyType.RESIDENTIAL
    assert created_customer.properties.count() == 1
    assert "123 MG Road" in str(prop)


@pytest.mark.django_db
def test_booking_created_with_default_status_pending(booking_data):
    booking = Booking.objects.create(**booking_data)

    assert booking.pk is not None
    assert booking.status == Booking.BookingStatus.PENDING
    assert booking.assigned_contractor_id is None
    assert booking.notes == ""
    assert booking.price == Decimal("75.00")


@pytest.mark.django_db
def test_booking_price_must_be_positive(booking_data):
    booking_data["price"] = Decimal("0.00")
    booking = Booking(**booking_data)

    with pytest.raises(ValidationError):
        booking.full_clean()


@pytest.mark.django_db
def test_booking_full_clean_succeeds_for_valid_unsaved_instance(booking_data):
    booking = Booking(**booking_data)
    booking.full_clean()


@pytest.mark.django_db
def test_duplicate_active_booking_raises_integrity_error(booking_data):
    Booking.objects.create(**booking_data)

    with pytest.raises(IntegrityError):
        Booking.objects.create(**booking_data)


@pytest.mark.django_db
def test_multiple_cancelled_bookings_allowed(booking_data):
    first = Booking.objects.create(
        **booking_data,
        status=Booking.BookingStatus.CANCELLED,
    )
    second = Booking.objects.create(
        **booking_data,
        status=Booking.BookingStatus.CANCELLED,
    )

    assert first.pk is not None
    assert second.pk is not None
    assert first.pk != second.pk


@pytest.mark.django_db
def test_rebooking_allowed_after_cancellation(booking_data):
    original = Booking.objects.create(**booking_data)
    original.status = Booking.BookingStatus.CANCELLED
    original.save()

    rebooked = Booking.objects.create(**booking_data)

    assert rebooked.pk is not None
    assert rebooked.pk != original.pk
    assert rebooked.status == Booking.BookingStatus.PENDING

    with pytest.raises(IntegrityError):
        Booking.objects.create(**booking_data)


@pytest.mark.django_db
def test_booking_different_service_or_date_allowed(booking_data):
    Booking.objects.create(**booking_data)

    different_service = Booking.objects.create(
        **{**booking_data, "service_type": Booking.ServiceType.SNOW_REMOVAL}
    )
    different_date = Booking.objects.create(
        **{**booking_data, "scheduled_date": booking_data["scheduled_date"] + timedelta(days=1)}
    )

    assert different_service.pk is not None
    assert different_date.pk is not None


@pytest.mark.django_db
def test_booking_status_history_created_and_ordered(booking_data):
    booking = Booking.objects.create(**booking_data)

    BookingStatusHistory.objects.create(
        booking=booking,
        from_status=None,
        to_status=Booking.BookingStatus.PENDING,
    )
    BookingStatusHistory.objects.create(
        booking=booking,
        from_status=Booking.BookingStatus.PENDING,
        to_status=Booking.BookingStatus.ASSIGNED,
    )

    history = list(booking.status_history.all())
    assert len(history) == 2
    assert history[0].from_status is None
    assert history[0].to_status == Booking.BookingStatus.PENDING
    assert history[1].from_status == Booking.BookingStatus.PENDING
    assert history[1].to_status == Booking.BookingStatus.ASSIGNED
