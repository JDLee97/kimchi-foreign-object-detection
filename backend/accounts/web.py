"""
[STEP 4 · 6회차] 화면(HTML) View — HTML 틀만 반환, 권한 검사 없음(데이터는 API가 지킴)
ensure_csrf_cookie: refresh·logout에 쓸 csrftoken 쿠키를 내려줌 (04 1.2절)
"""
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie


@ensure_csrf_cookie
def login_page(request):
    return render(request, 'accounts/login.html')          # S01


@ensure_csrf_cookie
def signup_page(request):
    return render(request, 'accounts/signup.html')         # S02


@ensure_csrf_cookie
def users_page(request):
    return render(request, 'accounts/users.html')          # S04


@ensure_csrf_cookie
def ready_page(request):
    return render(request, 'accounts/ready.html')          # S15

