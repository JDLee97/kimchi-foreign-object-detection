"""
[STEP 3 · 5회차] 역할 권한 클래스 (04 API명세서 1.2절)
Django IsAdminUser(is_staff 기준)는 쓰지 않고 app_user.role로 판단
"""
from rest_framework.permissions import BasePermission

from .models import AccountStatus, Role


class IsActiveAccount(BasePermission):
    """매 요청 account_status = ACTIVE 재확인 (비활성화된 계정의 남은 access 토큰 차단)"""

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False            # → 401 (IsAuthenticated와 같이 씀)
        if user.account_status == AccountStatus.ACTIVE:
            return True
        if user.account_status == AccountStatus.PENDING:
            self.message, self.code = '승인 대기 중인 계정입니다', 'ACCOUNT_PENDING'
        else:
            self.message, self.code = '비활성화된 계정입니다', 'ACCOUNT_INACTIVE'
        return False


class _RolePermission(BasePermission):
    role = None
    message = '권한이 없습니다'
    code = 'PERMISSION_DENIED'

    def has_permission(self, request, view):
        return getattr(request.user, 'role', None) == self.role


class IsOperator(_RolePermission):
    role = Role.OPERATOR


class IsAdminRole(_RolePermission):
    role = Role.ADMIN
