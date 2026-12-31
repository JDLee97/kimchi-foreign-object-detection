from rest_framework.routers import SimpleRouter

from .live_views import DeviceViewSet, LiveSessionViewSet
from .model_views import AiModelViewSet
from .views import InspectionViewSet

router = SimpleRouter(trailing_slash=True)
router.register('inspections', InspectionViewSet, basename='inspection')
router.register('devices', DeviceViewSet, basename='device')
router.register('live-sessions', LiveSessionViewSet, basename='live-session')
router.register('models', AiModelViewSet, basename='ai-model')
urlpatterns = router.urls
