from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.bookings.models import Booking, Customer, Property


@pytest.fixture
def customer_data():
    return {
        "name": "Aarav Sharma",
        "email": "aarav@example.com",
        "phone": "9876543210",
    }


@pytest.fixture
def created_customer(customer_data):
    return Customer.objects.create(**customer_data)


@pytest.fixture
def property_data(created_customer):
    return {
        "customer": created_customer,
        "address": "123 MG Road",
        "city": "Indore",
        "zip_code": "452001",
        "size": Property.PropertySize.MEDIUM,
        "property_type": Property.PropertyType.RESIDENTIAL,
    }


@pytest.fixture
def created_property(property_data):
    return Property.objects.create(**property_data)


@pytest.fixture
def booking_data(created_customer, created_property):
    return {
        "customer": created_customer,
        "property": created_property,
        "service_type": Booking.ServiceType.LAWN_MOWING,
        "scheduled_date": date.today() + timedelta(days=2),
        "price": Decimal("75.00"),
    }


@pytest.fixture
def auth_client():
    user = User.objects.create_user(
        username="bookingtestuser",
        password="testpass123",
    )
    refresh = RefreshToken.for_user(user)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
    return client
