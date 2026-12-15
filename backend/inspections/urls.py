from rest_framework.routers import SimpleRouter

from .views import InspectionViewSet

router = SimpleRouter(trailing_slash=True)
router.register('inspections', InspectionViewSet, basename='inspection')
urlpatterns = router.urls
