from django.db import transaction

from apps.contractors.models import Contractor


def get_all_contractors():
    """
    Returns all contractors ordered by newest first.
    Views call this instead of querying the DB directly.
    """
    return Contractor.objects.all().order_by('-created_at')


def get_contractor_by_id(contractor_id):
    """
    Fetches a single contractor by ID.
    Raises Contractor.DoesNotExist if not found.
    View catches this and returns 404.
    """
    return Contractor.objects.get(pk=contractor_id)


def create_contractor(data):
    """
    Creates a new contractor from validated serializer data.
    All business logic for creation lives here, not in the view.
    """
    return Contractor.objects.create(**data)


def get_available_contractors(city: str, service_type: str):
    """Return active, available contractors matching city and service type."""
    return Contractor.objects.filter(
        is_active=True,
        is_available=True,
        city__iexact=city.strip(),
        service_type=service_type,
    ).order_by('-rating', '-total_jobs_completed')


def update_contractor_availability(contractor_id: int, is_available: bool):
    """Atomically lock and update a contractor's availability flag."""
    with transaction.atomic():
        contractor = Contractor.objects.select_for_update().get(pk=contractor_id)
        contractor.is_available = is_available
        contractor.save(update_fields=['is_available', 'updated_at'])
    return contractor