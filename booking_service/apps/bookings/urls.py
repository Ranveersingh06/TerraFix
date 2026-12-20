from rest_framework.routers import DefaultRouter

from apps.bookings.views import BookingViewSet, CustomerViewSet, PropertyViewSet

router = DefaultRouter()
router.register(r"customers", CustomerViewSet, basename="customer")
router.register(r"properties", PropertyViewSet, basename="property")
router.register(r"bookings", BookingViewSet, basename="booking")

urlpatterns = router.urls
