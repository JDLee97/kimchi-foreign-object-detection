"""[STEP 4 · 6회차] 검사 화면 View"""
from django.conf import settings
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie


@ensure_csrf_cookie
def photo_page(request):
    return render(request, 'inspections/photo.html')       # S03


@ensure_csrf_cookie
def today_page(request):
    return render(request, 'inspections/today.html')       # S05


@ensure_csrf_cookie
def live_page(request):
    interval = settings.LIVE_FRAME_INTERVAL_SECONDS
    return render(request, 'inspections/live.html',        # S04
                  {'interval': interval, 'per_minute': 60 // interval,
                   'camera_interval': settings.LIVE_CAMERA_INTERVAL_SECONDS})


@ensure_csrf_cookie
def dashboard_page(request):
    return render(request, 'manage/dashboard.html')        # S06


@ensure_csrf_cookie
def operations_page(request):
    return render(request, 'manage/operations.html')       # S07


@ensure_csrf_cookie
def models_page(request):
    return render(request, 'manage/models.html')           # S08
