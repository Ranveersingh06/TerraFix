from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.bookings import services
from apps.bookings.exceptions import (
    ContractorNotAvailableError,
    DuplicateBookingError,
    InvalidStatusTransitionError,
    PropertyOwnershipError,
)
from apps.bookings.models import Booking, Customer, Property
from apps.bookings.serializers import (
    BookingReadSerializer,
    BookingStatusUpdateSerializer,
    BookingWriteSerializer,
    CustomerReadSerializer,
    CustomerWriteSerializer,
    PropertyReadSerializer,
    PropertyWriteSerializer,
)


class CustomerViewSet(viewsets.ModelViewSet):
    queryset = Customer.objects.all().order_by("-created_at")
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.action in ["list", "retrieve"]:
            return CustomerReadSerializer
        return CustomerWriteSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        customer = serializer.save()
        return Response(
            CustomerReadSerializer(customer).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["get"])
    def bookings(self, request, pk=None):
        """Return all bookings for a single customer."""
        customer = self.get_object()
        customer_bookings = services.get_customer_bookings(customer.pk)
        return Response(BookingReadSerializer(customer_bookings, many=True).data)


class PropertyViewSet(viewsets.ModelViewSet):
    queryset = Property.objects.select_related("customer").order_by("-created_at")
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.action in ["list", "retrieve"]:
            return PropertyReadSerializer
        return PropertyWriteSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        prop = serializer.save()
        return Response(
            PropertyReadSerializer(prop).data,
            status=status.HTTP_201_CREATED,
        )


class BookingViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return services.get_all_bookings()

    def get_serializer_class(self):
        if self.action in ["list", "retrieve"]:
            return BookingReadSerializer
        if self.action == "update_status":
            return BookingStatusUpdateSerializer
        return BookingWriteSerializer

    def retrieve(self, request, pk=None, *args, **kwargs):
        try:
            booking = services.get_booking_by_id(pk)
        except Booking.DoesNotExist as exc:
            raise NotFound("Booking not found.") from exc
        return Response(BookingReadSerializer(booking).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            booking = services.create_booking(
                customer=serializer.validated_data["customer"],
                prop=serializer.validated_data["property"],
                service_type=serializer.validated_data["service_type"],
                scheduled_date=serializer.validated_data["scheduled_date"],
                notes=serializer.validated_data.get("notes", ""),
            )
        except DuplicateBookingError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        except (PropertyOwnershipError, ValueError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            BookingReadSerializer(booking).data,
            status=status.HTTP_201_CREATED,
        )

    def _transition_status_response(self, booking_id, target_status):
        try:
            booking = services.transition_booking_status(booking_id, target_status)
        except Booking.DoesNotExist as exc:
            raise NotFound("Booking not found.") from exc
        except InvalidStatusTransitionError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(BookingReadSerializer(booking).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["patch"], url_path="status")
    def update_status(self, request, pk=None):
        """Transition a booking to a new valid status."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return self._transition_status_response(pk, serializer.validated_data["status"])

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """Cancel an eligible booking so the slot can be rebooked."""
        try:
            booking = services.cancel_booking(pk)
        except Booking.DoesNotExist as exc:
            raise NotFound("Booking not found.") from exc
        except InvalidStatusTransitionError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(BookingReadSerializer(booking).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        """Assign an available contractor to a PENDING booking."""
        try:
            booking = services.assign_contractor(pk)
        except Booking.DoesNotExist as exc:
            raise NotFound("Booking not found.") from exc
        except InvalidStatusTransitionError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except ContractorNotAvailableError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(BookingReadSerializer(booking).data, status=status.HTTP_200_OK)
