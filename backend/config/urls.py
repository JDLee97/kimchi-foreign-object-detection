from django.urls import include, path

from accounts import web as aweb
from inspections import web as iweb
from inspections.metrics import metrics_view
from inspections.pipeline_metrics import pipeline_metrics
from pipeline.views import DashboardView

urlpatterns = [
    # API
    path('api/', include('accounts.urls')),
    path('api/', include('inspections.urls')),
    path('api/dashboard/daily/', DashboardView.as_view()),
    path('api/', include('pipeline.urls')),
    # [STEP 4 · 6회차] 화면 (05 화면설계서 1.1 화면 목록)
    path('login/', aweb.login_page),
    path('signup/', aweb.signup_page),
    path('manage/users/', aweb.users_page),
    path('inspect/photo/', iweb.photo_page),
    path('inspect/live/', iweb.live_page),
    path('inspect/today/', iweb.today_page),
    path('manage/dashboard/', iweb.dashboard_page),
    path('manage/operations/', iweb.operations_page),
    path('manage/models/', iweb.models_page),
    # [12-5] Prometheus 수집 주소 (monitoring/prometheus.yml)
    path('metrics', metrics_view),
    path('pipeline-metrics', pipeline_metrics),
]
