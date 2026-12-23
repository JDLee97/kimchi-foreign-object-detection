"""
[STEP 1 · 3회차] pipeline_run (집계 실행 기록), mart_daily, mart_defect_daily (게시 결과)
근거: 03 테이블명세서 T09·T13·T14, 4장 제약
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
    retry_of_run = models.ForeignKey('self', on_delete=models.PROTECT, null=True, blank=True,
                                     related_name='retries')
    status = models.CharField(max_length=12, choices=RunStatus.choices, default=RunStatus.RUNNING)
    scope = models.JSONField()               # {date_from, date_to, source_mode}
    cutoff_at = models.DateTimeField()
    checkpoint = models.JSONField(default=dict)
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    error_code = models.CharField(max_length=64, null=True, blank=True)
    report_path = models.TextField(null=True, blank=True)
    output_dir = models.CharField(max_length=255, null=True, blank=True)
    row_count = models.IntegerField(null=True, blank=True)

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
            models.CheckConstraint(condition=Q(row_count__isnull=True) | Q(row_count__gte=0),
                                   name='run_row_count_valid'),
            # 03 6절 '부분 UNIQUE (제안)': RUNNING인 행은 하나만
            models.UniqueConstraint(fields=['status'], condition=Q(status='RUNNING'), name='run_one_running'),
        ]


# ------------------------------------------------------------- T13 mart_daily
class MartDaily(models.Model):
    """날짜(KST)별 실시간 검사 판정 건수"""
    run = models.ForeignKey(PipelineRun, on_delete=models.PROTECT)
    inspected_date = models.DateField(unique=True)
    ok_count = models.IntegerField(default=0)
    ng_count = models.IntegerField(default=0)
    unknown_count = models.IntegerField(default=0)
    failed_count = models.IntegerField(default=0)      # 실시간은 실패를 저장하지 않아 항상 0

    class Meta:
        db_table = 'mart_daily'
        constraints = [
            models.CheckConstraint(condition=Q(ok_count__gte=0) & Q(ng_count__gte=0)
                                   & Q(unknown_count__gte=0) & Q(failed_count__gte=0),
                                   name='mart_daily_counts_valid'),
        ]


# ------------------------------------------------------ T14 mart_defect_daily
class MartDefectDaily(models.Model):
    """날짜(KST) × 이물 유형별 검출 박스 수"""
    run = models.ForeignKey(PipelineRun, on_delete=models.PROTECT)
    inspected_date = models.DateField()
    class_label = models.CharField(max_length=50)
    box_count = models.IntegerField(default=0)

    class Meta:
        db_table = 'mart_defect_daily'
        constraints = [
            models.UniqueConstraint(fields=['inspected_date', 'class_label'], name='mart_defect_date_class_uk'),
            models.CheckConstraint(condition=Q(box_count__gte=0), name='mart_defect_box_count_valid'),
        ]
