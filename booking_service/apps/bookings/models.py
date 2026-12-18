from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Case, Q, Value, When


class Customer(models.Model):
    name = models.CharField(max_length=100, blank=False)
    email = models.EmailField(unique=True, blank=False)
    phone = models.CharField(max_length=15, blank=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

    class Meta:
        db_table = "customers"
        ordering = ["-created_at"]


class Property(models.Model):
    class PropertySize(models.TextChoices):
        SMALL = "SMALL", "Small"
        MEDIUM = "MEDIUM", "Medium"
        LARGE = "LARGE", "Large"

    class PropertyType(models.TextChoices):
        RESIDENTIAL = "RESIDENTIAL", "Residential"
        COMMERCIAL = "COMMERCIAL", "Commercial"

    customer = models.ForeignKey(
        Customer,
        on_delete=models.CASCADE,
        related_name="properties",
    )
    address = models.CharField(max_length=255, blank=False)
    city = models.CharField(max_length=100, blank=False)
    zip_code = models.CharField(max_length=10, blank=False)
    size = models.CharField(
        max_length=20,
        choices=PropertySize.choices,
        blank=False,
    )
    property_type = models.CharField(
        max_length=20,
        choices=PropertyType.choices,
        blank=False,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.address}, {self.city}"

    class Meta:
        db_table = "properties"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["city"], name="idx_properties_city"),
        ]


class Booking(models.Model):
    class ServiceType(models.TextChoices):
        LAWN_MOWING = "LAWN_MOWING", "Lawn Mowing"
        SNOW_REMOVAL = "SNOW_REMOVAL", "Snow Removal"
        LEAF_CLEANUP = "LEAF_CLEANUP", "Leaf Cleanup"
        YARD_CLEANUP = "YARD_CLEANUP", "Yard Cleanup"

    class BookingStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ASSIGNED = "ASSIGNED", "Assigned"
        CONTRACTOR_EN_ROUTE = "CONTRACTOR_EN_ROUTE", "Contractor En Route"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    customer = models.ForeignKey(
        Customer,
        on_delete=models.CASCADE,
        related_name="bookings",
    )
    property = models.ForeignKey(
        Property,
        on_delete=models.CASCADE,
        related_name="bookings",
    )
    service_type = models.CharField(
        max_length=50,
        choices=ServiceType.choices,
        blank=False,
    )
    scheduled_date = models.DateField()
    status = models.CharField(
        max_length=30,
        choices=BookingStatus.choices,
        default=BookingStatus.PENDING,
    )
    # Cross-service reference to contractor_service (no cross-DB foreign key).
    assigned_contractor_id = models.PositiveIntegerField(null=True, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    notes = models.TextField(blank=True, default="")

    # Stored generated column (1 when active, NULL when CANCELLED) so MySQL
    # enforces single-active-booking uniqueness while allowing multiple cancelled rows.
    active_lock = models.GeneratedField(
        expression=Case(
            When(~Q(status="CANCELLED"), then=Value(1)),
            default=Value(None),
            output_field=models.PositiveSmallIntegerField(),
        ),
        output_field=models.PositiveSmallIntegerField(),
        db_persist=True,
        null=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Booking #{self.pk} ({self.service_type} - {self.status})"

    def clean(self):
        super().clean()
        if self.price is not None and self.price <= 0:
            raise ValidationError({"price": "Price must be greater than zero."})

    def validate_constraints(self, exclude=None):
        # active_lock is a DB-computed GeneratedField and unreadable on unsaved models;
        # MySQL enforces unique_active_booking on INSERT/UPDATE.
        exclude = set(exclude or ())
        exclude.add("active_lock")
        super().validate_constraints(exclude=exclude)

    class Meta:
        db_table = "bookings"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"], name="idx_bookings_status"),
            models.Index(fields=["scheduled_date"], name="idx_bookings_scheduled_date"),
            models.Index(
                fields=["property", "service_type", "scheduled_date"],
                name="idx_bookings_lookup",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["property", "service_type", "scheduled_date", "active_lock"],
                name="unique_active_booking",
            ),
        ]


class BookingStatusHistory(models.Model):
    booking = models.ForeignKey(
        Booking,
        on_delete=models.CASCADE,
        related_name="status_history",
    )
    from_status = models.CharField(
        max_length=30,
        choices=Booking.BookingStatus.choices,
        null=True,
        blank=True,
    )
    to_status = models.CharField(
        max_length=30,
        choices=Booking.BookingStatus.choices,
        blank=False,
    )
    changed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Booking #{self.booking_id}: {self.from_status} -> {self.to_status}"

    class Meta:
        db_table = "booking_status_history"
        ordering = ["changed_at"]
