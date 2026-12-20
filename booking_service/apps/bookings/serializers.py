from datetime import date

from rest_framework import serializers

from apps.bookings.models import Booking, BookingStatusHistory, Customer, Property


class CustomerReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ["id", "name", "email", "phone", "created_at", "updated_at"]
        read_only_fields = fields


class CustomerWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ["name", "email", "phone"]

    def validate_phone(self, value):
        if not value.isdigit():
            raise serializers.ValidationError("Phone number must contain digits only.")
        return value


class PropertyReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Property
        fields = [
            "id",
            "customer",
            "address",
            "city",
            "zip_code",
            "size",
            "property_type",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class PropertyWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Property
        fields = ["customer", "address", "city", "zip_code", "size", "property_type"]


class BookingStatusHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = BookingStatusHistory
        fields = ["id", "from_status", "to_status", "changed_at"]
        read_only_fields = fields


class BookingReadSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    property_address = serializers.CharField(source="property.address", read_only=True)
    property_city = serializers.CharField(source="property.city", read_only=True)
    status_history = BookingStatusHistorySerializer(many=True, read_only=True)

    class Meta:
        model = Booking
        fields = [
            "id",
            "customer",
            "customer_name",
            "property",
            "property_address",
            "property_city",
            "service_type",
            "scheduled_date",
            "status",
            "assigned_contractor_id",
            "price",
            "notes",
            "status_history",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class BookingWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Booking
        fields = ["customer", "property", "service_type", "scheduled_date", "notes"]

    def validate_scheduled_date(self, value):
        if value < date.today():
            raise serializers.ValidationError("Scheduled date cannot be in the past.")
        return value

    def validate(self, attrs):
        customer = attrs.get("customer")
        prop = attrs.get("property")
        service_type = attrs.get("service_type")
        scheduled_date = attrs.get("scheduled_date")

        if customer and prop and prop.customer_id != customer.id:
            raise serializers.ValidationError(
                {"property": "Property does not belong to this customer."}
            )

        if prop and service_type and scheduled_date:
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
                raise serializers.ValidationError(
                    "An active booking already exists for this property, service, and date."
                )

        return attrs


class BookingStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Booking.BookingStatus.choices)
