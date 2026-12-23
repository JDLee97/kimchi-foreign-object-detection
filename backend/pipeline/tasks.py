"""Celery 워커가 실행하는 집계 작업 (04 API-23·26)"""
from celery import shared_task

from . import aggregate


@shared_task
def run_pipeline(run_pk):
    aggregate.execute(run_pk)
