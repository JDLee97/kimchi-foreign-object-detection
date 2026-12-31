from rest_framework.routers import SimpleRouter

from .views import PipelineRunViewSet

router = SimpleRouter(trailing_slash=True, use_regex_path=False)
router.register('pipeline-runs', PipelineRunViewSet, basename='pipeline-run')
urlpatterns = router.urls
