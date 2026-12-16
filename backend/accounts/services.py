"""
[STEP 3 · 5회차] 계정 상태 바꾸기 (03_01 4.2절 상태 전이, 04 API-07)
is_active는 이 함수 한 곳에서만 account_status와 함께 바꾼다 (03 1절 제안)
"""
from django.db import transaction
from django.utils import timezone

from .models import AccountStatus as S, User

ALLOWED = {(S.PENDING, S.ACTIVE), (S.ACTIVE, S.INACTIVE), (S.INACTIVE, S.ACTIVE)}


class AccountError(Exception):
    def __init__(self, http, code, message):
        self.http, self.error_code, self.message = http, code, message


def change_account(admin: User, target: User, new_status=None, new_role=None):
    if admin.pk == target.pk:
        raise AccountError(409, 'SELF_CHANGE_FORBIDDEN', '자기 계정은 바꿀 수 없습니다')
    with transaction.atomic():
        target = User.objects.select_for_update().get(pk=target.pk)
        now = timezone.now()
        if new_status and new_status != target.account_status:
            if (target.account_status, new_status) not in ALLOWED:
                raise AccountError(400, 'VALIDATION_ERROR', '허용되지 않은 상태 변경입니다')
            if target.account_status == S.PENDING:              # 승인
                if not new_role:
                    raise AccountError(400, 'VALIDATION_ERROR', '역할을 선택하세요')
                target.approved_by, target.approved_at = admin, now
            if new_status == S.INACTIVE:
                target.deactivated_at = now
            if target.account_status == S.INACTIVE and new_status == S.ACTIVE:
                target.deactivated_at = None                     # 재활성화
            target.account_status = new_status
            target.is_active = new_status == S.ACTIVE
        elif new_role and target.account_status != S.ACTIVE and not new_status:
            raise AccountError(400, 'VALIDATION_ERROR', '역할 변경은 활성 계정만 가능합니다')
        if new_role:
            target.role = new_role
        target.save()
    return target
