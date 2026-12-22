from datetime import date
from decimal import Decimal
import logging

from django.db import IntegrityError, transaction

from apps.bookings.clients.contractor_client import ContractorClient
from apps.bookings.exceptions import (
    ContractorNotAvailableError,
    DuplicateBookingError,
    InvalidStatusTransitionError,
    PropertyOwnershipError,
)
from apps.bookings.models import Booking, BookingStatusHistory

logger = logging.getLogger(__name__)

BASE_PRICES = {
    Booking.ServiceType.LAWN_MOWING: Decimal("50.00"),
    Booking.ServiceType.SNOW_REMOVAL: Decimal("70.00"),
    Booking.ServiceType.LEAF_CLEANUP: Decimal("60.00"),
    Booking.ServiceType.YARD_CLEANUP: Decimal("80.00"),
}

SIZE_MULTIPLIERS = {
    "SMALL": Decimal("1.0"),
    "MEDIUM": Decimal("1.5"),
    "LARGE": Decimal("2.0"),
}

ALLOWED_TRANSITIONS = {
    Booking.BookingStatus.PENDING: {
        Booking.BookingStatus.ASSIGNED,
        Booking.BookingStatus.CANCELLED,
    },
    Booking.BookingStatus.ASSIGNED: {
        Booking.BookingStatus.CONTRACTOR_EN_ROUTE,
        Booking.BookingStatus.CANCELLED,
    },
    Booking.BookingStatus.CONTRACTOR_EN_ROUTE: {
        Booking.BookingStatus.IN_PROGRESS,
        Booking.BookingStatus.CANCELLED,
    },
    Booking.BookingStatus.IN_PROGRESS: {
        Booking.BookingStatus.COMPLETED,
    },
    Booking.BookingStatus.COMPLETED: set(),
    Booking.BookingStatus.CANCELLED: set(),
}


def calculate_price(service_type: str, property_size: str) -> Decimal:
    """Compute booking price server-side from service base price and property size."""
    if service_type not in BASE_PRICES:
        raise ValueError(f"Unsupported service type: {service_type}")
    if property_size not in SIZE_MULTIPLIERS:
        raise ValueError(f"Unsupported property size: {property_size}")

    total = BASE_PRICES[service_type] * SIZE_MULTIPLIERS[property_size]
    return total.quantize(Decimal("0.01"))


def get_all_bookings():
    """Return all bookings with related customer and property preloaded."""
    return Booking.objects.select_related("customer", "property").order_by("-created_at")


def get_booking_by_id(booking_id: int) -> Booking:
    """Fetch a single booking with its relations and status history."""
    return (
        Booking.objects.select_related("customer", "property")
        .prefetch_related("status_history")
        .get(pk=booking_id)
    )


def get_customer_bookings(customer_id: int):
    """Return all bookings belonging to a customer, newest first."""
    return (
        Booking.objects.filter(customer_id=customer_id)
        .select_related("customer", "property")
        .order_by("-created_at")
    )


def create_booking(
    *,
    customer,
    prop,
    service_type: str,
    scheduled_date: date,
    notes: str = "",
) -> Booking:
    """Validate ownership/duplicates, price server-side, and create booking + initial history."""
    if prop.customer_id != customer.id:
        raise PropertyOwnershipError("Property does not belong to this customer.")
    if scheduled_date < date.today():
        raise ValueError("Scheduled date cannot be in the past.")

    price = calculate_price(service_type, prop.size)

    with transaction.atomic():
        duplicate_exists = (
            Booking.objects.filter(
                property=prop,
                service_type=service_type,
                scheduled_date=scheduled_date,
            )
            .exclude(status=Booking.BookingStatus.CANCELLED)
            .exists()
        )
        if duplicate_exists:
            raise DuplicateBookingError(
                "An active booking already exists for this property, service, and date."
            )

        try:
            booking = Booking.objects.create(
                customer=customer,
                property=prop,
                service_type=service_type,
                scheduled_date=scheduled_date,
                price=price,
                notes=notes,
            )
        except IntegrityError as exc:
            # Safety net if two concurrent requests pass the pre-check simultaneously.
            raise DuplicateBookingError(
                "An active booking already exists for this property, service, and date."
            ) from exc

        BookingStatusHistory.objects.create(
            booking=booking,
            from_status=None,
            to_status=Booking.BookingStatus.PENDING,
        )

    return booking


def transition_booking_status(booking_id: int, to_status: str) -> Booking:
    """Lock the booking row, validate the state transition, update status, and log history."""
    with transaction.atomic():
        booking = Booking.objects.select_for_update().get(pk=booking_id)
        allowed = ALLOWED_TRANSITIONS.get(booking.status, set())
        if to_status not in allowed:
            raise InvalidStatusTransitionError(
                f"Cannot transition booking from {booking.status} to {to_status}."
            )

        from_status = booking.status
        booking.status = to_status
        booking.save(update_fields=["status", "updated_at"])

        BookingStatusHistory.objects.create(
            booking=booking,
            from_status=from_status,
            to_status=to_status,
        )

    return booking


def cancel_booking(
    booking_id: int,
    client: ContractorClient | None = None,
) -> Booking:
    """Cancel an eligible booking and release any assigned contractor best-effort."""
    with transaction.atomic():
        booking = Booking.objects.select_for_update().get(pk=booking_id)
        allowed = ALLOWED_TRANSITIONS.get(booking.status, set())
        if Booking.BookingStatus.CANCELLED not in allowed:
            raise InvalidStatusTransitionError(
                f"Cannot transition booking from {booking.status} to {Booking.BookingStatus.CANCELLED}."
            )

        from_status = booking.status
        prev_contractor_id = booking.assigned_contractor_id
        booking.status = Booking.BookingStatus.CANCELLED
        booking.save(update_fields=["status", "updated_at"])

        BookingStatusHistory.objects.create(
            booking=booking,
            from_status=from_status,
            to_status=Booking.BookingStatus.CANCELLED,
        )

    if prev_contractor_id:
        resolved_client = client or ContractorClient()
        try:
            resolved_client.update_contractor_availability(prev_contractor_id, True)
        except ContractorNotAvailableError as exc:
            logger.warning(
                "Failed to release contractor %s after cancelling booking %s: %s",
                prev_contractor_id,
                booking.pk,
                exc,
            )

    return booking


def assign_contractor(
    booking_id: int,
    client: ContractorClient | None = None,
) -> Booking:
    """Atomically lock booking, pick top available contractor, reserve them, and save."""
    resolved_client = client or ContractorClient()

    with transaction.atomic():
        booking = (
            Booking.objects.select_related("property")
            .select_for_update()
            .get(pk=booking_id)
        )
        allowed = ALLOWED_TRANSITIONS.get(booking.status, set())
        if Booking.BookingStatus.ASSIGNED not in allowed:
            raise InvalidStatusTransitionError(
                f"Cannot transition booking from {booking.status} to {Booking.BookingStatus.ASSIGNED}."
            )

        candidates = resolved_client.find_available_contractors(
            city=booking.property.city,
            service_type=booking.service_type,
        )
        if not candidates:
            raise ContractorNotAvailableError(
                "No available contractors found for this city and service."
            )

        contractor_id = candidates[0]["id"]
        resolved_client.update_contractor_availability(contractor_id, False)

        from_status = booking.status
        try:
            booking.assigned_contractor_id = contractor_id
            booking.status = Booking.BookingStatus.ASSIGNED
            booking.save(
                update_fields=["assigned_contractor_id", "status", "updated_at"]
            )
            BookingStatusHistory.objects.create(
                booking=booking,
                from_status=from_status,
                to_status=Booking.BookingStatus.ASSIGNED,
            )
        except Exception:
            try:
                resolved_client.update_contractor_availability(contractor_id, True)
            except ContractorNotAvailableError as exc:
                logger.warning(
                    "Compensating release failed for contractor %s: %s",
                    contractor_id,
                    exc,
                )
            raise

    return booking
