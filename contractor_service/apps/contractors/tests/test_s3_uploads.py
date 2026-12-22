import re
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.contractors.models import Contractor, ContractorDocument, ContractorPhoto
from apps.contractors.storage import S3UploadError, S3ValidationError, upload_file_to_s3


@pytest.mark.django_db
def test_contractor_document_and_photo_models_created(contractor_data):
    contractor = Contractor.objects.create(**contractor_data)

    doc = ContractorDocument.objects.create(
        contractor=contractor,
        document_type=ContractorDocument.DocumentType.LICENSE,
        file_url="https://bucket.s3.ap-south-1.amazonaws.com/documents/1/abc.pdf",
        s3_key="documents/1/abc.pdf",
    )
    photo = ContractorPhoto.objects.create(
        contractor=contractor,
        caption="Front lawn before mowing",
        file_url="https://bucket.s3.ap-south-1.amazonaws.com/photos/1/xyz.jpg",
        s3_key="photos/1/xyz.jpg",
    )

    assert doc.is_verified is False
    assert contractor.documents.count() == 1
    assert contractor.photos.count() == 1
    assert photo.caption == "Front lawn before mowing"


def test_upload_file_to_s3_generates_uuid_key_and_validates(settings):
    settings.AWS_STORAGE_BUCKET_NAME = "taskeasy-dev-bucket"
    settings.AWS_S3_REGION_NAME = "ap-south-1"
    settings.AWS_ACCESS_KEY_ID = "test-key"
    settings.AWS_SECRET_ACCESS_KEY = "test-secret"

    pdf = SimpleUploadedFile("license.pdf", b"%PDF-1.4 content", content_type="application/pdf")

    with patch("apps.contractors.storage.boto3.client") as mock_boto_client:
        mock_s3 = MagicMock()
        mock_boto_client.return_value = mock_s3

        s3_key, file_url = upload_file_to_s3(pdf, folder="documents", contractor_id=12)

    assert re.match(r"^documents/12/[0-9a-f-]+\.pdf$", s3_key)
    assert file_url == f"https://taskeasy-dev-bucket.s3.ap-south-1.amazonaws.com/{s3_key}"
    mock_s3.upload_fileobj.assert_called_once()

    bad_file = SimpleUploadedFile("malware.exe", b"mz", content_type="application/octet-stream")
    with pytest.raises(S3ValidationError):
        upload_file_to_s3(bad_file, folder="documents", contractor_id=12)

    huge_file = SimpleUploadedFile("huge.jpg", b"x" * (5 * 1024 * 1024 + 1), content_type="image/jpeg")
    with pytest.raises(S3ValidationError):
        upload_file_to_s3(huge_file, folder="photos", contractor_id=12)

    with patch("apps.contractors.storage.boto3.client") as mock_boto_client:
        mock_boto_client.return_value.upload_fileobj.side_effect = ClientError(
            {"Error": {"Code": "500", "Message": "S3 down"}}, "PutObject"
        )
        pdf2 = SimpleUploadedFile("cert.pdf", b"%PDF-1.4 content", content_type="application/pdf")
        with pytest.raises(S3UploadError):
            upload_file_to_s3(pdf2, folder="documents", contractor_id=12)


@pytest.mark.django_db
def test_upload_contractor_document_endpoint(auth_client, contractor_data, settings):
    settings.AWS_STORAGE_BUCKET_NAME = "taskeasy-dev-bucket"
    settings.AWS_S3_REGION_NAME = "ap-south-1"
    contractor = Contractor.objects.create(**contractor_data)

    unauth = APIClient().post(f"/api/v1/contractors/{contractor.pk}/documents/")
    assert unauth.status_code == 401

    pdf = SimpleUploadedFile("insurance.pdf", b"%PDF-1.4 body", content_type="application/pdf")
    with patch("apps.contractors.storage.boto3.client"):
        res = auth_client.post(
            f"/api/v1/contractors/{contractor.pk}/documents/",
            data={"document_type": ContractorDocument.DocumentType.INSURANCE, "file": pdf},
            format="multipart",
        )

    assert res.status_code == 201
    assert res.data["document_type"] == ContractorDocument.DocumentType.INSURANCE
    assert res.data["s3_key"].startswith(f"documents/{contractor.pk}/")
    assert contractor.documents.count() == 1

    bad = SimpleUploadedFile("notes.txt", b"hello", content_type="text/plain")
    bad_res = auth_client.post(
        f"/api/v1/contractors/{contractor.pk}/documents/",
        data={"document_type": ContractorDocument.DocumentType.LICENSE, "file": bad},
        format="multipart",
    )
    assert bad_res.status_code == 400


@pytest.mark.django_db
def test_upload_contractor_photo_endpoint_and_s3_failure(
    auth_client, contractor_data, settings
):
    settings.AWS_STORAGE_BUCKET_NAME = "taskeasy-dev-bucket"
    settings.AWS_S3_REGION_NAME = "ap-south-1"
    contractor = Contractor.objects.create(**contractor_data)

    photo = SimpleUploadedFile("lawn.jpg", b"jpeg-bytes", content_type="image/jpeg")
    with patch("apps.contractors.storage.boto3.client"):
        res = auth_client.post(
            f"/api/v1/contractors/{contractor.pk}/photos/",
            data={"caption": "After cleanup", "file": photo},
            format="multipart",
        )

    assert res.status_code == 201
    assert res.data["caption"] == "After cleanup"
    assert res.data["s3_key"].startswith(f"photos/{contractor.pk}/")
    assert contractor.photos.count() == 1

    photo2 = SimpleUploadedFile("lawn2.png", b"png-bytes", content_type="image/png")
    with patch("apps.contractors.storage.boto3.client") as mock_boto_client:
        mock_boto_client.return_value.upload_fileobj.side_effect = ClientError(
            {"Error": {"Code": "InternalError", "Message": "Down"}}, "PutObject"
        )
        fail_res = auth_client.post(
            f"/api/v1/contractors/{contractor.pk}/photos/",
            data={"caption": "Will fail", "file": photo2},
            format="multipart",
        )

    assert fail_res.status_code == 502
    assert contractor.photos.count() == 1
