from django.urls import include, path

from accounts import web as aweb
from inspections import web as iweb

urlpatterns = [
    # API
    path('api/', include('accounts.urls')),
    path('api/', include('inspections.urls')),
    # [STEP 4 · 6회차] 화면 (05 화면설계서 1.1 화면 목록)
    path('login/', aweb.login_page),
    path('signup/', aweb.signup_page),
    path('manage/users/', aweb.users_page),
    path('ready/', aweb.ready_page),
    path('inspect/photo/', iweb.photo_page),
    path('inspect/today/', iweb.today_page),
]
