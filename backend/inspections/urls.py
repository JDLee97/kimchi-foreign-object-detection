from django.urls import path
from rest_framework.routers import SimpleRouter

from . import camera
from .views import InspectionViewSet

router = SimpleRouter(trailing_slash=True)
router.register('inspections', InspectionViewSet, basename='inspection')
urlpatterns = router.urls + [
    # [16-03 STEP 6] 버튼으로 카메라 촬영
    path('camera/requests/', camera.CameraRequestView.as_view()),
    path('camera/requests/<uuid:rid>/', camera.CameraRequestDetailView.as_view()),
    path('camera/claim/', camera.CameraClaimView.as_view()),
    path('camera/<uuid:rid>/', camera.CameraPhotoView.as_view()),
]
