from django.db import models
from django.core.exceptions import ValidationError


class Contractor(models.Model):
    class ServiceType(models.TextChoices):
        LAWN_MOWING = "LAWN_MOWING", "Lawn Mowing"
        SNOW_REMOVAL = "SNOW_REMOVAL", "Snow Removal"
        LEAF_CLEANUP = "LEAF_CLEANUP", "Leaf Cleanup"
        YARD_CLEANUP = "YARD_CLEANUP", "Yard Cleanup"

    name = models.CharField(max_length=100, blank=False)
    email = models.EmailField(unique=True, blank=False)
    phone = models.CharField(max_length=15, blank=False)
    city = models.CharField(max_length=100, blank=False)
    zip_code = models.CharField(max_length=10, blank=False)

    service_type = models.CharField(
        max_length=50,
        choices=ServiceType.choices,
        blank=False,
    )

    is_active = models.BooleanField(default=True)
    is_available = models.BooleanField(default=True)
    is_verified = models.BooleanField(default=False)

    rating = models.DecimalField(
        max_digits=3,
        decimal_places=1,
        default=0.0,
    )

    total_jobs_completed = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

    def clean(self):
        super().clean()

        if self.rating > 5.0:
            raise ValidationError(
                {"rating": "Rating cannot be greater than 5.0"}
            )

    class Meta:
        db_table = "contractors"
        ordering = ["-created_at"]


class ContractorDocument(models.Model):
    class DocumentType(models.TextChoices):
        LICENSE = "LICENSE", "License"
        INSURANCE = "INSURANCE", "Insurance"
        CERTIFICATION = "CERTIFICATION", "Certification"

    contractor = models.ForeignKey(
        Contractor,
        on_delete=models.CASCADE,
        related_name="documents",
    )
    document_type = models.CharField(
        max_length=30,
        choices=DocumentType.choices,
        blank=False,
    )
    file_url = models.URLField(max_length=500, blank=False)
    s3_key = models.CharField(max_length=255, blank=False)
    is_verified = models.BooleanField(default=False)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.contractor.name} - {self.document_type}"

    class Meta:
        db_table = "contractor_documents"
        ordering = ["-uploaded_at"]


class ContractorPhoto(models.Model):
    contractor = models.ForeignKey(
        Contractor,
        on_delete=models.CASCADE,
        related_name="photos",
    )
    caption = models.CharField(max_length=200, blank=True, default="")
    file_url = models.URLField(max_length=500, blank=False)
    s3_key = models.CharField(max_length=255, blank=False)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.contractor.name} photo ({self.pk})"

    class Meta:
        db_table = "contractor_photos"
        ordering = ["-uploaded_at"]