class BookingError(Exception):
    """Base exception for booking domain errors."""


class InvalidStatusTransitionError(BookingError):
    """Raised when a booking cannot move from its current status to the target status."""


class DuplicateBookingError(BookingError):
    """Raised when an active booking already exists for the same property, service, and date."""


class PropertyOwnershipError(BookingError):
    """Raised when a customer attempts to book a property they do not own."""


class ContractorNotAvailableError(BookingError):
    """Raised when no eligible contractor is available for assignment."""
