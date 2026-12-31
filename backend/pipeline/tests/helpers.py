"""집계 테스트 공통: 임시 warehouse 폴더, 실시간 검사 결과 만들기"""
import shutil
import tempfile
import uuid
from datetime import datetime, timedelta, timezone as dt_tz
from pathlib import Path

from django.test import override_settings
from django.utils import timezone

from accounts.models import User
from inspections.models import (AiModel, DetectionResult, Device, InferenceEvent, InspectionJob,
                                LiveSession)
from pipeline import aggregate
from pipeline.models import MartDaily, MartDefectDaily, PipelineRun

LABELS = {'leaf_paper': 0, 'plastic_stone_metal': 1, 'branch': 2, 'insect': 3}


def utc(text):
    return datetime.fromisoformat(text).replace(tzinfo=dt_tz.utc)


def user(username, role):
    return User.objects.create(username=username, name=username, email=f'{username}@example.com', role=role,
                               account_status='ACTIVE', is_active=True)


class WarehouseMixin:
    """setUp에서 use_warehouse()를 부름. 실제 warehouse 폴더는 건드리지 않음"""

    def use_warehouse(self):
        self.root = Path(tempfile.mkdtemp(prefix='warehouse_'))
        self.addCleanup(shutil.rmtree, self.root, True)
        s = override_settings(WAREHOUSE_ROOT=self.root)
        s.enable()
        self.addCleanup(s.disable)
        self.now = timezone.now()

    def session(self):
        if not hasattr(self, '_session'):
            self._session = LiveSession.objects.create(
                user=user('live01', 'OPERATOR'), device=Device.objects.get(pk=1),
                ai_model=AiModel.objects.get(pk=1), status='ENDED', ended_at=timezone.now() + timedelta(days=1))
        return self._session

    def event(self, occurred, decision='OK', labels=(), recorded=None, count=None, model=None, photo=False):
        """검사 1건 저장. occurred는 UTC 글자, recorded(저장 시각)의 기본값은 1시간 전"""
        model = model or AiModel.objects.get(pk=1)
        source = {'session': None if photo else self.session()}
        if photo:
            source.update(source_mode='PHOTO', job=InspectionJob.objects.create(
                request_id=uuid.uuid4().hex, user=self.session().user, ai_model=model))
        e = InferenceEvent.objects.create(**{
            'source_mode': 'LIVE', 'inference_ms': 1, 'ai_model': model, 'model_version': model.model_version,
            'rule_version': model.rule_version, 'ai_decision': decision, 'image_width': 640, 'image_height': 480,
            'detection_count': len(labels) if count is None else count, 'occurred_at': utc(occurred), **source})
        DetectionResult.objects.bulk_create([
            DetectionResult(event=e, detection_index=i, class_id=LABELS.get(label, 99), class_label=label,
                            confidence=.9, bbox=[1, 1, 9, 9]) for i, label in enumerate(labels)])
        InferenceEvent.objects.filter(pk=e.pk).update(recorded_at=recorded or self.now - timedelta(hours=1))
        return e

    def run_between(self, first, last, cutoff=None, execute=True, **kw):
        run = PipelineRun.objects.create(
            scope={'date_from': first, 'date_to': last, 'source_mode': 'LIVE'},
            cutoff_at=cutoff or self.now, started_at=timezone.now(), **kw)
        if execute:
            aggregate.execute(run.pk)
            run.refresh_from_db()
        return run

    def mart(self):
        """{'날짜': (ok, ng, unknown)}, {('날짜', 유형): 박스 수}"""
        return ({str(m.inspected_date): (m.ok_count, m.ng_count, m.unknown_count) for m in MartDaily.objects.all()},
                {(str(m.inspected_date), m.class_label): m.box_count for m in MartDefectDaily.objects.all()})
