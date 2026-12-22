from rest_framework import serializers
from apps.contractors.models import Contractor, ContractorDocument, ContractorPhoto


class ContractorReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contractor
        fields = [
            'id', 'name', 'email', 'phone', 'city', 'zip_code',
            'service_type', 'is_verified', 'is_active', 'is_available',
            'rating', 'total_jobs_completed', 'created_at'
        ]
        read_only_fields = fields


class ContractorWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contractor
        fields = [
            'name', 'email', 'phone', 'city', 'zip_code', 'service_type'
        ]

    def validate_email(self, value):
        instance = self.instance
        if Contractor.objects.filter(email=value).exclude(
            pk=instance.pk if instance else None
        ).exists():
            raise serializers.ValidationError("A contractor with this email already exists.")
        return value

    def validate_phone(self, value):
        if not value.isdigit():
            raise serializers.ValidationError("Phone number must contain digits only.")
        return value


class ContractorAvailabilitySerializer(serializers.Serializer):
    is_available = serializers.BooleanField()


class ContractorDocumentUploadSerializer(serializers.Serializer):
    document_type = serializers.ChoiceField(choices=ContractorDocument.DocumentType.choices)
    file = serializers.FileField()


class ContractorDocumentReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContractorDocument
        fields = ["id", "contractor", "document_type", "file_url", "s3_key", "is_verified", "uploaded_at"]
        read_only_fields = fields


class ContractorPhotoUploadSerializer(serializers.Serializer):
    caption = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    file = serializers.FileField()


class ContractorPhotoReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContractorPhoto
        fields = ["id", "contractor", "caption", "file_url", "s3_key", "uploaded_at"]
        read_only_fields = fields


ContractorSerializer = ContractorWriteSerializer