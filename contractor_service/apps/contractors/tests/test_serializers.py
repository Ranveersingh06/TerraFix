import pytest
from apps.contractors.models import Contractor
from apps.contractors.serializers import ContractorSerializer, ContractorReadSerializer


@pytest.mark.django_db
def test_valid_data_passes_serializer(contractor_data):
    serializer = ContractorSerializer(data=contractor_data)
    assert serializer.is_valid(), serializer.errors


@pytest.mark.django_db
def test_invalid_email_is_rejected(contractor_data):
    contractor_data["email"] = "notanemail"
    serializer = ContractorSerializer(data=contractor_data)
    assert not serializer.is_valid()
    assert "email" in serializer.errors


@pytest.mark.django_db
def test_non_digit_phone_is_rejected(contractor_data):
    contractor_data["phone"] = "123-abc"
    serializer = ContractorSerializer(data=contractor_data)
    assert not serializer.is_valid()
    assert "phone" in serializer.errors


@pytest.mark.django_db
def test_missing_required_field_is_rejected(contractor_data):
    contractor_data.pop("name")
    serializer = ContractorSerializer(data=contractor_data)
    assert not serializer.is_valid()
    assert "name" in serializer.errors


@pytest.mark.django_db
def test_read_only_fields_cannot_be_written(contractor_data):
    contractor_data["is_verified"] = True
    contractor_data["rating"] = 5.0
    serializer = ContractorSerializer(data=contractor_data)
    assert serializer.is_valid(), serializer.errors
    assert "is_verified" not in serializer.validated_data
    assert "rating" not in serializer.validated_data


@pytest.mark.django_db
def test_serializer_returns_correct_fields_in_output(contractor_data):
    contractor = Contractor.objects.create(**contractor_data)
    serializer = ContractorReadSerializer(contractor)
    data = serializer.data

    assert "is_verified" in data
    assert "rating" in data
    assert "total_jobs_completed" in data
    assert "created_at" in data
    assert "name" in data
    assert "email" in data