from rest_framework import serializers
from apps.contractors.models import Contractor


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


ContractorSerializer = ContractorWriteSerializer