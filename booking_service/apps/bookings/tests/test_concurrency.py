from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Barrier

import pytest
from django.db import connections

from apps.bookings import services
from apps.bookings.exceptions import (
    DuplicateBookingError,
    InvalidStatusTransitionError,
)
from apps.bookings.models import Booking


class _FakeContractorClient:
    def __init__(self):
        self.reserved_ids = []

    def find_available_contractors(self, city: str, service_type: str):
        return [{"id": 101, "name": "Top Contractor", "city": city}]

    def update_contractor_availability(self, contractor_id: int, is_available: bool):
        self.reserved_ids.append((contractor_id, is_available))
        return {"id": contractor_id, "is_available": is_available}


@pytest.mark.django_db(transaction=True)
def test_concurrent_create_booking_allows_only_one_active_booking(
    created_customer, created_property
):
    scheduled = date.today() + timedelta(days=6)
    barrier = Barrier(2)

    def attempt_create():
        barrier.wait(timeout=5)
        try:
            return services.create_booking(
                customer=created_customer,
                prop=created_property,
                service_type=Booking.ServiceType.LAWN_MOWING,
                scheduled_date=scheduled,
            )
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(attempt_create) for _ in range(2)]
        successes = []
        duplicate_errors = []
        for future in futures:
            try:
                successes.append(future.result())
            except DuplicateBookingError as exc:
                duplicate_errors.append(exc)

    assert len(successes) == 1
    assert len(duplicate_errors) == 1
    assert (
        Booking.objects.filter(
            property=created_property,
            service_type=Booking.ServiceType.LAWN_MOWING,
            scheduled_date=scheduled,
        )
        .exclude(status=Booking.BookingStatus.CANCELLED)
        .count()
        == 1
    )


@pytest.mark.django_db(transaction=True)
def test_concurrent_assign_contractor_allows_only_one_assignment(
    created_customer, created_property
):
    booking = services.create_booking(
        customer=created_customer,
        prop=created_property,
        service_type=Booking.ServiceType.SNOW_REMOVAL,
        scheduled_date=date.today() + timedelta(days=7),
    )
    fake_client = _FakeContractorClient()
    barrier = Barrier(2)

    def attempt_assign():
        barrier.wait(timeout=5)
        try:
            return services.assign_contractor(booking.pk, client=fake_client)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(attempt_assign) for _ in range(2)]
        successes = []
        transition_errors = []
        for future in futures:
            try:
                successes.append(future.result())
            except InvalidStatusTransitionError as exc:
                transition_errors.append(exc)

    assert len(successes) == 1
    assert len(transition_errors) == 1
    assert fake_client.reserved_ids == [(101, False)]

    booking.refresh_from_db()
    assert booking.status == Booking.BookingStatus.ASSIGNED
    assert booking.assigned_contractor_id == 101
