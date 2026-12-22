from pathlib import Path
from uuid import uuid4

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024


class S3ValidationError(Exception):
    """Raised when an uploaded file fails extension or size validation."""


class S3UploadError(Exception):
    """Raised when uploading a file to AWS S3 fails."""


def _validate_upload(file_obj) -> str:
    ext = Path(getattr(file_obj, "name", "")).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise S3ValidationError(
            f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}."
        )

    size = getattr(file_obj, "size", None)
    if size is not None and (size <= 0 or size > MAX_FILE_SIZE_BYTES):
        raise S3ValidationError("File size must be between 1 byte and 5 MB.")

    return ext


def upload_file_to_s3(file_obj, *, folder: str, contractor_id: int) -> tuple[str, str]:
    """Validate file, generate a collision-free UUID S3 key, and upload via boto3."""
    ext = _validate_upload(file_obj)
    bucket = getattr(settings, "AWS_STORAGE_BUCKET_NAME", "")
    region = getattr(settings, "AWS_S3_REGION_NAME", "ap-south-1")
    if not bucket:
        raise S3UploadError("AWS_STORAGE_BUCKET_NAME is not configured.")

    s3_key = f"{folder}/{contractor_id}/{uuid4()}{ext}"
    content_type = getattr(file_obj, "content_type", None) or "application/octet-stream"

    try:
        client = boto3.client(
            "s3",
            aws_access_key_id=getattr(settings, "AWS_ACCESS_KEY_ID", None) or None,
            aws_secret_access_key=getattr(settings, "AWS_SECRET_ACCESS_KEY", None) or None,
            region_name=region,
        )
        client.upload_fileobj(
            file_obj,
            bucket,
            s3_key,
            ExtraArgs={"ContentType": content_type},
        )
    except (BotoCoreError, ClientError) as exc:
        raise S3UploadError("Failed to upload file to S3.") from exc

    file_url = f"https://{bucket}.s3.{region}.amazonaws.com/{s3_key}"
    return s3_key, file_url
