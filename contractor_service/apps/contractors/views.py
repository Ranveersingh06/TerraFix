from django.shortcuts import render
from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from apps.contractors.models import Contractor
from apps.contractors import services
from apps.contractors.serializers import (
    ContractorReadSerializer,
    ContractorWriteSerializer
)


class ContractorViewSet(viewsets.ModelViewSet):
    queryset = Contractor.objects.all().order_by('-created_at')
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.action in ['list', 'retrieve']:
            return ContractorReadSerializer
        return ContractorWriteSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        contractor = services.create_contractor(serializer.validated_data)
        response_serializer = ContractorReadSerializer(contractor)
        return Response(response_serializer.data, status=status.HTTP_201_CREATED)

# Create your views here.
