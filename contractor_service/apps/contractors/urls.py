from rest_framework.routers import DefaultRouter
from apps.contractors.views import ContractorViewSet

router = DefaultRouter()
router.register(r'contractors', ContractorViewSet, basename='contractor')

urlpatterns = router.urls