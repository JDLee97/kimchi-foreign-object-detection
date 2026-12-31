"""
집계 본체 (02 ERD 6장, 01 FR-D-02): Bronze → Silver → Gold → 마트 게시
- 워커(tasks.run_pipeline)가 execute(run.pk)를 부름. 운영 테이블은 읽기만 함
- 파일은 warehouse/{계층}/{이름}/part-{pipeline_run.id}.* 로 실행마다 추가
- Bronze는 직전 성공 이후 새 결과만 추출하지만 마트는 선택한 기간을 통째로 바꿈
  → Silver는 이어진 성공 실행들의 Bronze 파일을 모두 읽음 (checkpoint.bronze.parts)
- 건수의 단위는 모두 검사(event) 1건
"""
import json
import logging
import os
import shutil
from collections import Counter, defaultdict
from datetime import date, datetime, timezone as dt_tz
from pathlib import Path
from zoneinfo import ZoneInfo

import pyarrow as pa
import pyarrow.parquet as pq
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from inspections.models import AiModel, DetectionResult, InferenceEvent, SourceMode

from .models import MartDaily, MartDefectDaily, PipelineRun, RunStatus

log = logging.getLogger('pipeline')

KST = ZoneInfo('Asia/Seoul')
STAGES = ('bronze', 'silver', 'gold', 'publish')
EVENT, DETECTION, MODEL = 'inference_event', 'detection_result', 'ai_model'
REQUIRED = ('id', 'ai_decision', 'occurred_at', 'ai_model_id', 'detection_count')
MODEL_FIELDS = [f.attname for f in AiModel._meta.concrete_fields if f.attname != 'artifact_ref']

EVENT_SCHEMA = pa.schema([
    ('event_id', pa.string()), ('inspected_date', pa.date32()), ('occurred_at', pa.timestamp('us', tz='UTC')),
    ('ai_decision', pa.string()), ('ai_model_id', pa.int64()), ('detection_count', pa.int64())])
DETECTION_SCHEMA = pa.schema([
    ('detection_id', pa.int64()), ('event_id', pa.string()), ('inspected_date', pa.date32()),
    ('class_label', pa.string()), ('confidence', pa.float64())])


class StageError(Exception):
    """원인을 아는 단계 실패. code는 pipeline_run.error_code, 메시지는 checkpoint의 error"""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class RunStopped(Exception):
    """더 이상 RUNNING이 아닌 실행 (30분 정리 등) → 아무것도 바꾸지 않고 멈춤"""


# ------------------------------------------------------------------- 파일 위치
def bronze_path(source, run_pk):
    return Path('bronze') / source / f'part-{run_pk}.jsonl'


def silver_path(dataset, run_pk):
    return Path('silver') / dataset / f'part-{run_pk}.parquet'


def dead_letter_path(source, run_pk):
    return Path('dead_letter') / source / f'part-{run_pk}.jsonl'


def gold_path(run_pk):
    return Path('gold') / 'summary' / f'part-{run_pk}.json'


def report_path(run_pk):
    return Path('reports') / f'part-{run_pk}.json'


def stage_files(stage, run_pk):
    """단계가 만드는 파일. 재처리 때 이어 쓰거나, 실패했을 때 지우는 단위"""
    return {
        'bronze': [bronze_path(s, run_pk) for s in (EVENT, DETECTION, MODEL)],
        'silver': [f(s, run_pk) for f in (silver_path, dead_letter_path) for s in (EVENT, DETECTION)],
        'gold': [gold_path(run_pk), report_path(run_pk)],
        'publish': [],
    }[stage]


def full_path(rel):
    return Path(settings.WAREHOUSE_ROOT) / rel


def shown_path(rel):
    """DB에 적고 화면에 보이는 위치"""
    return str(Path('warehouse') / rel)


def read_report(run_pk):
    """품질 보고 (API-25 quality). 파일이 없으면 None"""
    try:
        return json.loads(full_path(report_path(run_pk)).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------------ 파일 읽기·쓰기
def _write(rel, write):
    """임시 파일에 다 쓴 뒤 이름을 바꿈 → 쓰다 만 파일이 남지 않음"""
    path = full_path(rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    try:
        write(tmp)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _to_json(value):
    return value.isoformat() if hasattr(value, 'isoformat') else str(value)      # 날짜·시각, UUID


def _write_jsonl(rel, rows):
    """반환: 쓴 줄 수"""
    count = 0

    def write(tmp):
        nonlocal count
        with open(tmp, 'w', encoding='utf-8') as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False, default=_to_json) + '\n')
                count += 1
    _write(rel, write)
    return count


def _write_json(rel, data):
    _write(rel, lambda tmp: tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8'))


def _read_jsonl(rel):
    with open(full_path(rel), encoding='utf-8') as f:
        for line in f:
            yield json.loads(line)


# ------------------------------------------------------------------ 실행 순서
def execute(run_pk):
    run = PipelineRun.objects.select_related('retry_of_run').get(pk=run_pk)
    if run.status != RunStatus.RUNNING:                    # 정리된 뒤 늦게 도착한 작업
        log.info('집계 건너뜀 run=%s status=%s', run_pk, run.status)
        return
    stage = 'bronze'
    try:
        if run.retry_of_run and not run.checkpoint:
            _inherit(run)
        for stage in STAGES:
            if run.checkpoint.get(stage, {}).get('status') == 'SUCCESS':
                continue                                   # 재처리: 이어 쓴 단계
            _save_stage(run, stage, {'status': 'RUNNING', 'error': None})
            result = STAGE_FUNCS[stage](run)
            if stage != 'publish':                         # publish는 마트와 같은 트랜잭션에서 저장
                _save_stage(run, stage, {'status': 'SUCCESS', 'error': None, **result})
    except RunStopped:
        _delete_files(stage, run.pk)
        log.info('집계 중단 run=%s stage=%s', run_pk, stage)
    except Exception as e:
        log.exception('집계 실패 run=%s stage=%s', run_pk, stage)
        _fail(run, stage, e)


def _save_stage(run, stage, value):
    run.checkpoint[stage] = value
    if not PipelineRun.objects.filter(pk=run.pk, status=RunStatus.RUNNING).update(checkpoint=run.checkpoint):
        raise RunStopped()


def _fail(run, stage, exc):
    known = isinstance(exc, StageError)
    # 건수 불일치는 품질 보고를 남겨 화면에서 확인할 수 있게 함
    keep_report = known and exc.code == 'COUNT_MISMATCH'
    if not keep_report:
        _delete_files(stage, run.pk)
    run.checkpoint[stage] = {**run.checkpoint.get(stage, {}), 'status': 'FAILED',
                             'error': str(exc) if known else type(exc).__name__}
    PipelineRun.objects.filter(pk=run.pk, status=RunStatus.RUNNING).update(
        status=RunStatus.FAILED, error_code=exc.code if known else f'{stage.upper()}_FAILED',
        checkpoint=run.checkpoint, ended_at=timezone.now(),
        report_path=shown_path(report_path(run.pk)) if keep_report else None)


def _delete_files(stage, run_pk):
    for rel in stage_files(stage, run_pk):
        try:
            full_path(rel).unlink(missing_ok=True)
        except OSError as e:                               # 못 지워도 실행 상태는 저장해야 함
            log.warning('파일 정리 실패 run=%s file=%s error=%s', run_pk, rel, type(e).__name__)


# --------------------------------------------------------------- 재처리 (API-26)
def _inherit(run):
    """원래 실행에서 성공한 단계의 파일을 새 번호로 복사 → 실패한 단계부터 실행"""
    origin = run.retry_of_run
    if run.cutoff_at != origin.cutoff_at:                  # 새 기준 시각으로 재처리 → Bronze부터
        return
    keep = []
    for stage in STAGES:
        if origin.checkpoint.get(stage, {}).get('status') != 'SUCCESS':
            break
        keep.append(stage)
    if origin.error_code == 'SILVER_REQUIRED_NULL':
        keep = []                                          # 빈 값이 Bronze에 들어 있음 → 다시 추출
    elif origin.error_code == 'COUNT_MISMATCH':
        keep = keep[:1]                                    # Silver 결과가 잘못됨 → 다시 정제
    if not keep:
        return
    parts = [run.pk if p == origin.pk else p for p in origin.checkpoint['bronze'].get('parts', [])]
    copies = [pair for s in keep for pair in zip(stage_files(s, origin.pk), stage_files(s, run.pk))]
    others = [p for p in parts if p != run.pk]
    if run.pk not in parts or not _bronze_exists(others) or not all(full_path(a).exists() for a, _ in copies):
        return                                             # 이어 쓸 파일이 없음 → Bronze부터
    for src, dest in copies:
        _write(dest, lambda tmp, src=src: shutil.copyfile(full_path(src), tmp))
    for stage in keep:
        value = dict(origin.checkpoint[stage])
        if stage == 'bronze':
            value['parts'] = parts
        _save_stage(run, stage, value)


# ------------------------------------------------------------------- 1. Bronze
def _bronze_exists(parts):
    return all(full_path(rel).exists() for p in parts for rel in stage_files('bronze', p))


def _previous_run(run):
    """이어서 추출할 직전 성공 실행. 이어진 Bronze 파일이 하나라도 없으면 None → 전체를 다시 추출"""
    prev = (PipelineRun.objects.filter(status=RunStatus.SUCCESS, cutoff_at__lte=run.cutoff_at)
            .order_by('-cutoff_at', '-pk').first())
    parts = prev and prev.checkpoint.get('bronze', {}).get('parts')
    if not parts:
        return None
    if not _bronze_exists(parts):
        log.warning('이전 Bronze 파일 없음 → 전체 다시 추출 run=%s', run.pk)
        return None
    return prev


def bronze(run):
    prev = _previous_run(run)
    events = InferenceEvent.objects.filter(source_mode=SourceMode.LIVE, recorded_at__lte=run.cutoff_at)
    if prev:
        events = events.filter(recorded_at__gt=prev.cutoff_at)
    extracted_at = datetime.now(dt_tz.utc)

    def rows(table, queryset, *fields):
        for payload in queryset.order_by('pk').values(*fields).iterator():
            yield {'schema_version': '1', 'source_table': table, 'source_pk': payload['id'],
                   'extracted_at': extracted_at, 'pipeline_run_id': run.pk, 'payload': payload}

    expected = events.count()
    out = _write_jsonl(bronze_path(EVENT, run.pk), rows(EVENT, events))
    _write_jsonl(bronze_path(DETECTION, run.pk),
                 rows(DETECTION, DetectionResult.objects.filter(event__in=events)))
    # 클래스 이름 확인 기준. 이전 Bronze의 결과에도 필요해서 매번 전체를 추출
    _write_jsonl(bronze_path(MODEL, run.pk), rows(MODEL, AiModel.objects.all(), *MODEL_FIELDS))
    parts = (prev.checkpoint['bronze']['parts'] if prev else []) + [run.pk]
    return {'in': expected, 'out': out, 'parts': parts}


# ------------------------------------------------------------------- 2. Silver
def _scope(run):
    return date.fromisoformat(run.scope['date_from']), date.fromisoformat(run.scope['date_to'])


def silver(run):
    first, last = _scope(run)
    parts = run.checkpoint['bronze']['parts']
    events, dates, source, duplicated = {}, {}, 0, 0
    for part in parts:
        for row in _read_jsonl(bronze_path(EVENT, part)):
            p = row['payload']
            missing = [k for k in REQUIRED if p.get(k) in (None, '')]
            if missing:
                raise StageError('SILVER_REQUIRED_NULL', f'필수값 누락: {", ".join(missing)}')
            day = datetime.fromisoformat(p['occurred_at']).astimezone(KST).date()
            if not first <= day <= last:
                continue
            source += 1
            if p['id'] in events:
                duplicated += 1
                continue
            events[p['id']], dates[p['id']] = row, day

    boxes = defaultdict(dict)                              # event_id → {박스 PK: 행}
    for part in parts:
        for row in _read_jsonl(bronze_path(DETECTION, part)):
            if row['payload']['event_id'] in events:
                boxes[row['payload']['event_id']][row['payload']['id']] = row

    labels = {r['payload']['id']: set(r['payload']['class_map'].values())
              for r in _read_jsonl(bronze_path(MODEL, run.pk))}
    clean, clean_boxes, dead, dead_boxes = [], [], [], []
    for event_id, row in events.items():
        p, mine = row['payload'], list(boxes[event_id].values())
        reason = None
        if len(mine) != p['detection_count']:
            reason = 'BOX_COUNT_MISMATCH'
        elif any(b['payload']['class_label'] not in labels.get(p['ai_model_id'], ()) for b in mine):
            reason = 'UNKNOWN_CLASS'
        if reason:                                         # 검사 1건을 박스와 함께 통째로 격리
            dead.append({**row, 'reason': reason})
            dead_boxes += [{**b, 'reason': reason} for b in mine]
            continue
        clean.append({'event_id': event_id, 'inspected_date': dates[event_id],
                      'occurred_at': datetime.fromisoformat(p['occurred_at']), 'ai_decision': p['ai_decision'],
                      'ai_model_id': p['ai_model_id'], 'detection_count': p['detection_count']})
        clean_boxes += [{'detection_id': b['payload']['id'], 'event_id': event_id,
                         'inspected_date': dates[event_id], 'class_label': b['payload']['class_label'],
                         'confidence': b['payload']['confidence']} for b in mine]

    for name, rows, schema in ((EVENT, clean, EVENT_SCHEMA), (DETECTION, clean_boxes, DETECTION_SCHEMA)):
        table = pa.Table.from_pylist(rows, schema=schema)
        _write(silver_path(name, run.pk), lambda tmp, table=table: pq.write_table(table, tmp))
    _write_jsonl(dead_letter_path(EVENT, run.pk), dead)
    _write_jsonl(dead_letter_path(DETECTION, run.pk), dead_boxes)
    return {'in': source, 'out': len(clean), 'excluded': duplicated + len(dead)}


# --------------------------------------------------------------------- 3. Gold
def _read_silver(name, run_pk):
    return pq.read_table(full_path(silver_path(name, run_pk))).to_pylist()


def gold(run):
    counts = run.checkpoint['silver']
    events = _read_silver(EVENT, run.pk)                   # 저장된 파일을 다시 읽어 건수를 확인
    report = {'source': counts['in'], 'clean': len(events), 'excluded': counts['excluded'],
              'dead_letter': sum(1 for _ in _read_jsonl(dead_letter_path(EVENT, run.pk)))}
    report['matched'] = report['source'] == report['clean'] + report['excluded']
    _write_json(report_path(run.pk), report)
    if not report['matched']:
        raise StageError('COUNT_MISMATCH', '원천 건수와 정제 + 제외 건수가 다름')

    daily, defects = defaultdict(Counter), Counter()
    for e in events:
        daily[e['inspected_date']][e['ai_decision']] += 1
    for d in _read_silver(DETECTION, run.pk):
        defects[d['inspected_date'], d['class_label']] += 1
    summary = {
        'daily': [{'date': day.isoformat(), 'ok': c['OK'], 'ng': c['NG'], 'unknown': c['UNKNOWN']}
                  for day, c in sorted(daily.items())],
        'defects': [{'date': day.isoformat(), 'class_label': label, 'box_count': n}
                    for (day, label), n in sorted(defects.items())],
    }
    _write_json(gold_path(run.pk), summary)
    return {'in': len(events), 'out': len(summary['daily']) + len(summary['defects'])}


# ---------------------------------------------------------------- 4. 마트 게시
def publish(run):
    summary = json.loads(full_path(gold_path(run.pk)).read_text(encoding='utf-8'))
    daily = [MartDaily(run=run, inspected_date=d['date'], ok_count=d['ok'], ng_count=d['ng'],
                       unknown_count=d['unknown']) for d in summary['daily']]
    defects = [MartDefectDaily(run=run, inspected_date=d['date'], class_label=d['class_label'],
                               box_count=d['box_count']) for d in summary['defects']]
    rows = len(daily) + len(defects)
    with transaction.atomic():
        locked = PipelineRun.objects.select_for_update().get(pk=run.pk)
        if locked.status != RunStatus.RUNNING:
            raise RunStopped()
        period = {'inspected_date__range': _scope(run)}
        MartDaily.objects.filter(**period).delete()
        MartDefectDaily.objects.filter(**period).delete()
        MartDaily.objects.bulk_create(daily)
        MartDefectDaily.objects.bulk_create(defects)
        PipelineRun.objects.filter(pk=run.pk).update(
            status=RunStatus.SUCCESS, ended_at=timezone.now(), row_count=rows,
            checkpoint={**run.checkpoint, 'publish': {'status': 'SUCCESS', 'in': rows, 'out': rows, 'error': None}},
            output_dir=shown_path(gold_path(run.pk)), report_path=shown_path(report_path(run.pk)))


STAGE_FUNCS = {'bronze': bronze, 'silver': silver, 'gold': gold, 'publish': publish}
