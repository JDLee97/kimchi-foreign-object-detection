"""
[STEP 1 · 3회차] pipeline_run (Lakehouse 배치 실행 기록)
근거: 03 테이블명세서 6절
"""
import uuid

from django.db import models
from django.db.models import Q


class RunStatus(models.TextChoices):
    RUNNING = 'RUNNING'
    SUCCESS = 'SUCCESS'
    FAILED = 'FAILED'


class PipelineRun(models.Model):
    run_id = models.UUIDField(unique=True, default=uuid.uuid4, editable=False)
    status = models.CharField(max_length=12, choices=RunStatus.choices, default=RunStatus.RUNNING)
    cutoff_at = models.DateTimeField()
    checkpoint = models.JSONField(default=dict)
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    error_code = models.CharField(max_length=64, null=True, blank=True)
    report_path = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'pipeline_run'
        indexes = [models.Index(fields=['status', 'started_at'], name='run_status_started_idx')]
        constraints = [
            models.CheckConstraint(condition=Q(status__in=RunStatus.values), name='run_status_valid'),
            models.CheckConstraint(condition=Q(status='RUNNING') | Q(ended_at__isnull=False),
                                   name='run_done_has_ended_at'),
            models.CheckConstraint(condition=~Q(status='FAILED') | Q(error_code__isnull=False),
                                   name='run_failed_has_error_code'),
            models.CheckConstraint(condition=~Q(status='SUCCESS') | Q(report_path__isnull=False),
                                   name='run_success_has_report'),
            # 03 6절 '부분 UNIQUE (제안)': RUNNING인 행은 하나만
            models.UniqueConstraint(fields=['status'], condition=Q(status='RUNNING'), name='run_one_running'),
        ]
