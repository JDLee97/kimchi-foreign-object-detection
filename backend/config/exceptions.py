"""
04 1.1절: DRF 기본 오류({"detail": ...})도 {"error_code", "message"} 한 형식으로 바꾼다.
"""
from rest_framework import exceptions
from rest_framework.views import exception_handler

CODE_MAP = {
    exceptions.ValidationError: 'VALIDATION_ERROR',
    exceptions.NotAuthenticated: 'TOKEN_INVALID',
    exceptions.AuthenticationFailed: 'TOKEN_INVALID',
    exceptions.PermissionDenied: 'PERMISSION_DENIED',
    exceptions.NotFound: 'NOT_FOUND',
}


def api_exception_handler(exc, context):
    from django.http import Http404
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    resp = exception_handler(exc, context)
    if resp is None:
        return None                                  # 500은 Django 기본 (SAVE_FAILED)
    code = CODE_MAP.get(type(exc), 'ERROR')
    # 권한 클래스가 정한 코드(ACCOUNT_PENDING 등)가 있으면 그것을 씀
    detail_code = getattr(getattr(exc, 'detail', None), 'code', None)
    if detail_code and detail_code.isupper():
        code = detail_code
    if isinstance(exc, exceptions.NotAuthenticated):
        code = 'TOKEN_INVALID'
    if isinstance(exc, exceptions.ValidationError):
        # [문서-S2-03] 04 1.1절 오류 형식엔 칸별 오류(fields)가 없음. S02는 칸마다 오류를 보여줘야 해서 넣음
        body = {'error_code': code, 'message': '입력값을 확인하세요', 'fields': resp.data}
    else:
        detail = resp.data.get('detail', '') if isinstance(resp.data, dict) else resp.data
        body = {'error_code': code, 'message': str(detail)}
    resp.data = body
    return resp
