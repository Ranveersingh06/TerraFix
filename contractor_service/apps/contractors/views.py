from django.shortcuts import render
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from apps.contractors.models import Contractor, ContractorDocument, ContractorPhoto
from apps.contractors import services
from apps.contractors.permissions import HasServiceTokenOrIsAuthenticated
from apps.contractors.serializers import (
    ContractorAvailabilitySerializer,
    ContractorDocumentReadSerializer,
    ContractorDocumentUploadSerializer,
    ContractorPhotoReadSerializer,
    ContractorPhotoUploadSerializer,
    ContractorReadSerializer,
    ContractorWriteSerializer
)
from apps.contractors.storage import S3UploadError, S3ValidationError, upload_file_to_s3


class ContractorViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return services.get_all_contractors()

    def get_serializer_class(self):
        if self.action in ['list', 'retrieve', 'available']:
            return ContractorReadSerializer
        if self.action == 'availability':
            return ContractorAvailabilitySerializer
        if self.action == 'documents':
            return ContractorDocumentUploadSerializer
        if self.action == 'photos':
            return ContractorPhotoUploadSerializer
        return ContractorWriteSerializer

    def retrieve(self, request, pk=None, *args, **kwargs):
        try:
            contractor = services.get_contractor_by_id(pk)
        except Contractor.DoesNotExist as exc:
            raise NotFound('Contractor not found.') from exc
        return Response(ContractorReadSerializer(contractor).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        contractor = services.create_contractor(serializer.validated_data)
        response_serializer = ContractorReadSerializer(contractor)
        return Response(response_serializer.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        contractor = serializer.save()
        return Response(ContractorReadSerializer(contractor).data)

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

    def _handle_s3_upload(self, contractor_id, file_obj, folder, create_record):
        try:
            contractor = services.get_contractor_by_id(contractor_id)
        except Contractor.DoesNotExist as exc:
            raise NotFound('Contractor not found.') from exc

        try:
            s3_key, file_url = upload_file_to_s3(
                file_obj, folder=folder, contractor_id=contractor.pk
            )
        except S3ValidationError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except S3UploadError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

        record = create_record(contractor, s3_key, file_url)
        return record

    @action(
        detail=True,
        methods=['post'],
        parser_classes=[MultiPartParser, FormParser],
    )
    def documents(self, request, pk=None):
        """Upload a contractor verification document to S3 and record its metadata."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        result = self._handle_s3_upload(
            pk,
            serializer.validated_data['file'],
            'documents',
            lambda contractor, s3_key, file_url: ContractorDocument.objects.create(
                contractor=contractor,
                document_type=serializer.validated_data['document_type'],
                s3_key=s3_key,
                file_url=file_url,
            ),
        )
        if isinstance(result, Response):
            return result
        return Response(
            ContractorDocumentReadSerializer(result).data,
            status=status.HTTP_201_CREATED,
        )

    @action(
        detail=True,
        methods=['post'],
        parser_classes=[MultiPartParser, FormParser],
    )
    def photos(self, request, pk=None):
        """Upload a contractor work photo to S3 and record its metadata."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        result = self._handle_s3_upload(
            pk,
            serializer.validated_data['file'],
            'photos',
            lambda contractor, s3_key, file_url: ContractorPhoto.objects.create(
                contractor=contractor,
                caption=serializer.validated_data.get('caption', ''),
                s3_key=s3_key,
                file_url=file_url,
            ),
        )
        if isinstance(result, Response):
            return result
        return Response(
            ContractorPhotoReadSerializer(result).data,
            status=status.HTTP_201_CREATED,
        )

# Create your views here.
