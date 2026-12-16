"""[STEP 4 · 6회차] 검사 화면 View"""
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie


@ensure_csrf_cookie
def photo_page(request):
    return render(request, 'inspections/photo.html')       # S03


@ensure_csrf_cookie
def today_page(request):
    return render(request, 'inspections/today.html')       # S06
