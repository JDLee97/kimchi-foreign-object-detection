from rest_framework.routers import SimpleRouter

from .live_views import DeviceViewSet, LiveSessionViewSet
from .views import InspectionViewSet

router = SimpleRouter(trailing_slash=True)
router.register('inspections', InspectionViewSet, basename='inspection')
router.register('devices', DeviceViewSet, basename='device')
router.register('live-sessions', LiveSessionViewSet, basename='live-session')
urlpatterns = router.urls
