from django.shortcuts import render
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from apps.contractors.models import Contractor
from apps.contractors import services
from apps.contractors.permissions import HasServiceTokenOrIsAuthenticated
from apps.contractors.serializers import (
    ContractorAvailabilitySerializer,
    ContractorReadSerializer,
    ContractorWriteSerializer
)


class ContractorViewSet(viewsets.ModelViewSet):
    queryset = Contractor.objects.all().order_by('-created_at')
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.action in ['list', 'retrieve', 'available']:
            return ContractorReadSerializer
        if self.action == 'availability':
            return ContractorAvailabilitySerializer
        return ContractorWriteSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        contractor = services.create_contractor(serializer.validated_data)
        response_serializer = ContractorReadSerializer(contractor)
        return Response(response_serializer.data, status=status.HTTP_201_CREATED)

    @action(
        detail=False,
        methods=['get'],
        permission_classes=[HasServiceTokenOrIsAuthenticated],
    )
    def available(self, request):
        """Return active, available contractors filtered by city and service_type."""
        city = request.query_params.get('city', '').strip()
        service_type = request.query_params.get('service_type', '').strip()
        if not city or not service_type:
            return Response(
                {'detail': 'Both city and service_type query parameters are required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        contractors = services.get_available_contractors(city, service_type)
        return Response(ContractorReadSerializer(contractors, many=True).data)

    @action(
        detail=True,
        methods=['patch'],
        permission_classes=[HasServiceTokenOrIsAuthenticated],
    )
    def availability(self, request, pk=None):
        """Toggle a contractor's availability flag."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            contractor = services.update_contractor_availability(
                pk, serializer.validated_data['is_available']
            )
        except Contractor.DoesNotExist as exc:
            raise NotFound('Contractor not found.') from exc
        return Response(ContractorReadSerializer(contractor).data)

# Create your views here.
