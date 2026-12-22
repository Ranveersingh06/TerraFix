from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.db import IntegrityError

from apps.bookings import services
from apps.bookings.exceptions import (
    ContractorNotAvailableError,
    DuplicateBookingError,
    InvalidStatusTransitionError,
    PropertyOwnershipError,
)
from apps.bookings.models import Booking, Customer


def test_calculate_price_for_service_and_property_sizes():
    assert services.calculate_price(
        Booking.ServiceType.LAWN_MOWING, "SMALL"
    ) == Decimal("50.00")
    assert services.calculate_price(
        Booking.ServiceType.LAWN_MOWING, "MEDIUM"
    ) == Decimal("75.00")
    assert services.calculate_price(
        Booking.ServiceType.LAWN_MOWING, "LARGE"
    ) == Decimal("100.00")
    assert services.calculate_price(
        Booking.ServiceType.SNOW_REMOVAL, "MEDIUM"
    ) == Decimal("105.00")


def test_calculate_price_invalid_inputs_raise_value_error():
    with pytest.raises(ValueError):
        services.calculate_price("UNKNOWN_SERVICE", "SMALL")

    with pytest.raises(ValueError):
        services.calculate_price(Booking.ServiceType.LAWN_MOWING, "HUGE")


@pytest.mark.django_db
def test_create_booking_computes_price_and_logs_initial_history(
    created_customer, created_property
):
    scheduled = date.today() + timedelta(days=3)
    booking = services.create_booking(
        customer=created_customer,
        prop=created_property,
        service_type=Booking.ServiceType.LAWN_MOWING,
        scheduled_date=scheduled,
        notes="Gate code 1234",
    )

    assert booking.pk is not None
    assert booking.status == Booking.BookingStatus.PENDING
    assert booking.price == Decimal("75.00")
    assert booking.notes == "Gate code 1234"

    history = list(booking.status_history.all())
    assert len(history) == 1
    assert history[0].from_status is None
    assert history[0].to_status == Booking.BookingStatus.PENDING


@pytest.mark.django_db
def test_create_booking_rejects_other_customers_property(created_property):
    other_customer = Customer.objects.create(
        name="Other Customer",
        email="other@example.com",
        phone="9123456789",
    )

    with pytest.raises(PropertyOwnershipError):
        services.create_booking(
            customer=other_customer,
            prop=created_property,
            service_type=Booking.ServiceType.LAWN_MOWING,
            scheduled_date=date.today() + timedelta(days=2),
        )


@pytest.mark.django_db
def test_create_booking_rejects_past_scheduled_date(
    created_customer, created_property
):
    with pytest.raises(ValueError):
        services.create_booking(
            customer=created_customer,
            prop=created_property,
            service_type=Booking.ServiceType.LAWN_MOWING,
            scheduled_date=date.today() - timedelta(days=1),
        )


@pytest.mark.django_db
def test_create_booking_rejects_duplicate_active_booking(
    created_customer, created_property
):
    scheduled = date.today() + timedelta(days=2)
    services.create_booking(
        customer=created_customer,
        prop=created_property,
        service_type=Booking.ServiceType.LAWN_MOWING,
        scheduled_date=scheduled,
    )

    with pytest.raises(DuplicateBookingError):
        services.create_booking(
            customer=created_customer,
            prop=created_property,
            service_type=Booking.ServiceType.LAWN_MOWING,
            scheduled_date=scheduled,
        )


@pytest.mark.django_db
def test_create_booking_allows_rebooking_after_cancellation(
    created_customer, created_property
):
    scheduled = date.today() + timedelta(days=2)
    first = services.create_booking(
        customer=created_customer,
        prop=created_property,
        service_type=Booking.ServiceType.LEAF_CLEANUP,
        scheduled_date=scheduled,
    )

    cancelled = services.cancel_booking(first.pk)
    assert cancelled.status == Booking.BookingStatus.CANCELLED

    rebooked = services.create_booking(
        customer=created_customer,
        prop=created_property,
        service_type=Booking.ServiceType.LEAF_CLEANUP,
        scheduled_date=scheduled,
    )

    assert rebooked.pk != first.pk
    assert rebooked.status == Booking.BookingStatus.PENDING
    assert rebooked.price == Decimal("90.00")


@pytest.mark.django_db
def test_create_booking_translates_db_integrity_error_to_duplicate_error(
    created_customer, created_property
):
    with patch.object(
        Booking.objects, "create", side_effect=IntegrityError("unique_active_booking")
    ):
        with pytest.raises(DuplicateBookingError):
            services.create_booking(
                customer=created_customer,
                prop=created_property,
                service_type=Booking.ServiceType.LAWN_MOWING,
                scheduled_date=date.today() + timedelta(days=4),
            )


@pytest.mark.django_db
def test_valid_status_transitions_flow_and_history(
    created_customer, created_property
):
    booking = services.create_booking(
        customer=created_customer,
        prop=created_property,
        service_type=Booking.ServiceType.YARD_CLEANUP,
        scheduled_date=date.today() + timedelta(days=5),
    )

    services.transition_booking_status(booking.pk, Booking.BookingStatus.ASSIGNED)
    services.transition_booking_status(
        booking.pk, Booking.BookingStatus.CONTRACTOR_EN_ROUTE
    )
    services.transition_booking_status(booking.pk, Booking.BookingStatus.IN_PROGRESS)
    completed = services.transition_booking_status(
        booking.pk, Booking.BookingStatus.COMPLETED
    )

    assert completed.status == Booking.BookingStatus.COMPLETED
    transitions = [
        (h.from_status, h.to_status) for h in completed.status_history.all()
    ]
    assert transitions == [
        (None, Booking.BookingStatus.PENDING),
        (Booking.BookingStatus.PENDING, Booking.BookingStatus.ASSIGNED),
        (
            Booking.BookingStatus.ASSIGNED,
            Booking.BookingStatus.CONTRACTOR_EN_ROUTE,
        ),
        (
            Booking.BookingStatus.CONTRACTOR_EN_ROUTE,
            Booking.BookingStatus.IN_PROGRESS,
        ),
        (Booking.BookingStatus.IN_PROGRESS, Booking.BookingStatus.COMPLETED),
    ]


@pytest.mark.django_db
def test_invalid_status_transitions_raise_error(
    created_customer, created_property
):
    booking = services.create_booking(
        customer=created_customer,
        prop=created_property,
        service_type=Booking.ServiceType.LAWN_MOWING,
        scheduled_date=date.today() + timedelta(days=2),
    )

    # Cannot jump straight from PENDING to COMPLETED
    with pytest.raises(InvalidStatusTransitionError):
        services.transition_booking_status(
            booking.pk, Booking.BookingStatus.COMPLETED
        )

    booking.refresh_from_db()
    assert booking.status == Booking.BookingStatus.PENDING
    assert booking.status_history.count() == 1

    # Cancel booking, then verify terminal state cannot transition further
    services.cancel_booking(booking.pk)
    with pytest.raises(InvalidStatusTransitionError):
        services.transition_booking_status(booking.pk, Booking.BookingStatus.ASSIGNED)


@pytest.mark.django_db
def test_in_progress_booking_cannot_be_cancelled(
    created_customer, created_property
):
    booking = services.create_booking(
        customer=created_customer,
        prop=created_property,
        service_type=Booking.ServiceType.LAWN_MOWING,
        scheduled_date=date.today() + timedelta(days=2),
    )
    services.transition_booking_status(booking.pk, Booking.BookingStatus.ASSIGNED)
    services.transition_booking_status(
        booking.pk, Booking.BookingStatus.CONTRACTOR_EN_ROUTE
    )
    services.transition_booking_status(booking.pk, Booking.BookingStatus.IN_PROGRESS)

    with pytest.raises(InvalidStatusTransitionError):
        services.cancel_booking(booking.pk)


@pytest.mark.django_db
def test_get_bookings_queries(created_customer, created_property):
    booking = services.create_booking(
        customer=created_customer,
        prop=created_property,
        service_type=Booking.ServiceType.LAWN_MOWING,
        scheduled_date=date.today() + timedelta(days=2),
    )

    assert list(services.get_all_bookings()) == [booking]
    assert services.get_booking_by_id(booking.pk) == booking
    assert list(services.get_customer_bookings(created_customer.pk)) == [booking]

    with pytest.raises(Booking.DoesNotExist):
        services.get_booking_by_id(99999)


@pytest.mark.django_db
def test_assign_contractor_assigns_top_contractor_and_logs_history(
    created_customer, created_property
):
    class StubClient:
        def __init__(self):
            self.calls = []

        def find_available_contractors(self, city, service_type):
            self.calls.append(("find", city, service_type))
            return [{"id": 42, "name": "Top Pro"}, {"id": 43, "name": "Backup Pro"}]

        def update_contractor_availability(self, contractor_id, is_available):
            self.calls.append(("availability", contractor_id, is_available))
            return {"id": contractor_id, "is_available": is_available}

    booking = services.create_booking(
        customer=created_customer,
        prop=created_property,
        service_type=Booking.ServiceType.LAWN_MOWING,
        scheduled_date=date.today() + timedelta(days=3),
    )
    stub = StubClient()

    assigned = services.assign_contractor(booking.pk, client=stub)

    assert assigned.status == Booking.BookingStatus.ASSIGNED
    assert assigned.assigned_contractor_id == 42
    assert stub.calls == [
        ("find", "Indore", Booking.ServiceType.LAWN_MOWING),
        ("availability", 42, False),
    ]
    assert assigned.status_history.last().to_status == Booking.BookingStatus.ASSIGNED


@pytest.mark.django_db
def test_assign_contractor_raises_when_none_available_and_releases_on_cancel(
    created_customer, created_property
):
    class EmptyClient:
        def find_available_contractors(self, city, service_type):
            return []

    booking = services.create_booking(
        customer=created_customer,
        prop=created_property,
        service_type=Booking.ServiceType.LAWN_MOWING,
        scheduled_date=date.today() + timedelta(days=3),
    )

    with pytest.raises(ContractorNotAvailableError):
        services.assign_contractor(booking.pk, client=EmptyClient())

    class ReleaseTrackingClient:
        def __init__(self):
            self.released = []

        def find_available_contractors(self, city, service_type):
            return [{"id": 77}]

        def update_contractor_availability(self, contractor_id, is_available):
            self.released.append((contractor_id, is_available))
            return {"id": contractor_id, "is_available": is_available}

    tracker = ReleaseTrackingClient()
    services.assign_contractor(booking.pk, client=tracker)
    cancelled = services.cancel_booking(booking.pk, client=tracker)

    assert cancelled.status == Booking.BookingStatus.CANCELLED
    assert tracker.released == [(77, False), (77, True)]


@pytest.mark.django_db
def test_assign_contractor_compensates_if_booking_save_fails(
    created_customer, created_property
):
    class RollbackClient:
        def __init__(self):
            self.calls = []

        def find_available_contractors(self, city, service_type):
            return [{"id": 55}]

        def update_contractor_availability(self, contractor_id, is_available):
            self.calls.append((contractor_id, is_available))
            return {"id": contractor_id, "is_available": is_available}

    booking = services.create_booking(
        customer=created_customer,
        prop=created_property,
        service_type=Booking.ServiceType.LAWN_MOWING,
        scheduled_date=date.today() + timedelta(days=4),
    )
    client = RollbackClient()

    with patch.object(Booking, "save", side_effect=RuntimeError("db failure")):
        with pytest.raises(RuntimeError):
            services.assign_contractor(booking.pk, client=client)

    assert client.calls == [(55, False), (55, True)]
