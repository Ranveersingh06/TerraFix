import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from apps.contractors.models import Contractor

@pytest.mark.django_db
def test_contractor_created_successfully(contractor_data):
    contractor = Contractor.objects.create(**contractor_data)

    assert contractor.pk is not None
    assert contractor.name == contractor_data["name"]
    assert contractor.email == contractor_data["email"]
    assert contractor.phone == contractor_data["phone"]
    assert contractor.city == contractor_data["city"]
    assert contractor.zip_code == contractor_data["zip_code"]
    assert contractor.service_type == contractor_data["service_type"]


@pytest.mark.django_db
def test_string_return_full_name(contractor_data):
    contractor = Contractor.objects.create(**contractor_data)

    assert str(contractor) == contractor_data["name"]


@pytest.mark.django_db
def test_unique_email(contractor_data):
    Contractor.objects.create(**contractor_data)

    with pytest.raises(IntegrityError):
        Contractor.objects.create(**contractor_data)


@pytest.mark.django_db
def test_required_fields_cannot_be_empty(contractor_data):
    contractor = Contractor(
        name="",
        email="",
        phone=contractor_data["phone"],
        city=contractor_data["city"],
        zip_code=contractor_data["zip_code"],
        service_type=contractor_data["service_type"],
    )

    with pytest.raises(ValidationError):
        contractor.full_clean()

@pytest.mark.django_db
def test_default_values_are_set_correctly(contractor_data):
    contractor = Contractor.objects.create(**contractor_data)

    assert contractor.is_active is True
    assert contractor.is_available is True
    assert contractor.is_verified is False
    assert contractor.rating == 0.0


@pytest.mark.django_db
def test_rating_cannot_exceed_five(contractor_data):
    contractor = Contractor(
        **contractor_data,
        rating=5.1,
    )

    with pytest.raises(ValidationError):
        contractor.full_clean()