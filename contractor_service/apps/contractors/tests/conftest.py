import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth.models import User


@pytest.fixture
def contractor_data():
    return {
        "name": "Ranveer",
        "email": "ranv@gmail.com",
        "phone": "3845837085",
        "city": "Indore",
        "zip_code": "452001",
        "service_type": "LAWN_MOWING"
    }


@pytest.fixture
def auth_client():
    user = User.objects.create_user(
        username="testuser",
        password="testpass123"
    )
    refresh = RefreshToken.for_user(user)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
    return client