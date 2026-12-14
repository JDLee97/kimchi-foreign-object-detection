"""
[STEP 3 · 5회차] 회원가입·로그인·토큰·회원관리 API (04 API-01~07)
- 로그인은 authenticate()·TokenObtainPairView를 쓰지 않음 (04 API-03 아래 설명: 401/403 구분 때문)
- refresh 토큰은 HttpOnly 쿠키, access는 응답 본문(화면은 메모리에만 보관)
"""
from django.conf import settings
from django.db import IntegrityError
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import status, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .models import AccountStatus, User
from .permissions import IsActiveAccount, IsAdminRole
from .serializers import (RegisterSerializer, UserRowSerializer, UserUpdateSerializer,
                          check_username_format)
from .services import AccountError, change_account

COOKIE = 'refresh'


def err(http, code, message):
    return Response({'error_code': code, 'message': message}, status=http)


def token_response(user, refresh=None):
    """API-03·04 공통 응답 + refresh 쿠키"""
    refresh = refresh or RefreshToken.for_user(user)
    access = refresh.access_token
    resp = Response({
        'access': str(access),
        'expires_in': int(settings.SIMPLE_JWT['ACCESS_TOKEN_LIFETIME'].total_seconds()),
        'user': {'id': user.id, 'username': user.username, 'name': user.name, 'role': user.role},
    })
    resp.set_cookie(COOKIE, str(refresh),
                    max_age=int(settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME'].total_seconds()),
                    httponly=True, secure=settings.REFRESH_COOKIE_SECURE, samesite='Lax',
                    path='/api/auth/')
    return resp


def status_error(user):
    if user.account_status == AccountStatus.PENDING:
        return err(403, 'ACCOUNT_PENDING', '관리자 승인 대기 중입니다')
    if user.account_status == AccountStatus.INACTIVE:
        return err(403, 'ACCOUNT_INACTIVE', '비활성화된 계정입니다')
    return None


# API-01 POST /api/auth/register/
class RegisterView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        s = RegisterSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        if User.objects.filter(username=d['username']).exists():
            return err(409, 'USERNAME_TAKEN', '이미 사용 중인 아이디입니다')
        user = User(username=d['username'], name=d['name'], phone=d.get('phone'),
                    email=d.get('email'))          # role NULL, PENDING, is_active False (모델 기본값)
        user.set_password(d['password'])
        try:
            user.save()
        except IntegrityError:                     # 중복 확인 뒤 다른 사람이 먼저 가입
            return err(409, 'USERNAME_TAKEN', '이미 사용 중인 아이디입니다')
        return Response({'id': user.id, 'username': user.username,
                         'account_status': user.account_status}, status=201)


# API-02 GET /api/auth/username-check/?username=
class UsernameCheckView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        username = request.query_params.get('username', '')
        try:
            check_username_format(username)
        except Exception as e:
            return err(400, 'VALIDATION_ERROR', str(e.detail[0]))
        return Response({'username': username,
                         'available': not User.objects.filter(username=username).exists()})


# API-03 POST /api/auth/login/
class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        username, password = request.data.get('username'), request.data.get('password')
        if not username or not password:
            return err(400, 'VALIDATION_ERROR', '아이디와 비밀번호를 입력하세요')
        user = User.objects.filter(username=username).first()
        if user is None or not user.check_password(password):
            return err(401, 'INVALID_CREDENTIALS', '아이디 또는 비밀번호가 올바르지 않습니다')
        # 비밀번호가 맞을 때만 승인 대기·비활성 안내
        return status_error(user) or token_response(user)


# API-04 POST /api/auth/refresh/  (쿠키 + CSRF)
@method_decorator(csrf_protect, name='dispatch')
class RefreshView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        raw = request.COOKIES.get(COOKIE)
        if not raw:   # 주의: RefreshToken(None)은 '새 빈 토큰'을 만들어 버림 → 직접 막아야 함
            return err(401, 'TOKEN_INVALID', '다시 로그인하세요')
        try:
            old = RefreshToken(raw)                # 서명·만료·블랙리스트 확인
            user = User.objects.get(pk=old['user_id'])
        except (TokenError, User.DoesNotExist, TypeError):
            return err(401, 'TOKEN_INVALID', '다시 로그인하세요')
        bad = status_error(user)
        if bad:
            return bad
        old.blacklist()                            # 회전: 이전 refresh 폐기
        return token_response(user)


# API-05 POST /api/auth/logout/
@method_decorator(csrf_protect, name='dispatch')
class LogoutView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        raw = request.COOKIES.get(COOKIE)
        try:
            if raw:
                RefreshToken(raw).blacklist()
        except (TokenError, TypeError):
            pass                                   # 이미 폐기돼도 204 (제안)
        resp = Response(status=204)
        resp.delete_cookie(COOKIE, path='/api/auth/')
        return resp


# API-06 GET /api/users/?status=   /   API-07 PATCH /api/users/{id}/
class UserViewSet(viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, IsActiveAccount, IsAdminRole]
    serializer_class = UserRowSerializer
    queryset = User.objects.all()

    def list(self, request):
        st = request.query_params.get('status', 'PENDING')
        if st not in [*AccountStatus.values, 'ALL']:
            return err(400, 'VALIDATION_ERROR', 'status 값이 올바르지 않습니다')
        qs = User.objects.order_by('-created_at')
        if st != 'ALL':
            qs = qs.filter(account_status=st)
        rows = UserRowSerializer(qs, many=True).data
        return Response({'count': len(rows), 'results': rows})

    def partial_update(self, request, pk=None):
        target = self.get_object()
        s = UserUpdateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            user = change_account(request.user, target, s.validated_data.get('account_status'),
                                  s.validated_data.get('role'))
        except AccountError as e:
            return err(e.http, e.error_code, e.message)
        return Response(UserRowSerializer(user).data)
