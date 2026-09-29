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