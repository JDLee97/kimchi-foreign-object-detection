"""
[STEP 3 · 5회차] JWT·권한 검증 = 06 실행검증 V01~V08, V30, V31 + CSRF
"""
from django.core.management import call_command
from rest_framework.test import APIClient, APITestCase

from accounts.models import User

PW = 'Kimchi!2345'


class AuthFlowTest(APITestCase):
    fixtures = ['ai_model_initial']

    def setUp(self):
        call_command('create_admin', username='admin', name='관리자', password=PW, stdout=open('/dev/null', 'w'))
        self.admin_access = self.login('admin').data['access']

    def login(self, username, password=PW, client=None):
        return (client or self.client).post('/api/auth/login/', {'username': username, 'password': password}, format='json')

    def register(self, username='worker01', **kw):
        data = {'username': username, 'password': PW, 'password_confirm': PW, 'name': '김작업',
                'phone': '', 'email': 'a@b.com', **kw}
        return self.client.post('/api/auth/register/', data, format='json')

    def as_admin(self):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f'Bearer {self.admin_access}')
        return c

    def approve(self, uid, role='OPERATOR'):
        return self.as_admin().patch(f'/api/users/{uid}/', {'account_status': 'ACTIVE', 'role': role}, format='json')

    # V01 가입 → 201, PENDING·role NULL (role 넣어도 무시)
    def test_V01_register(self):
        r = self.register(role='ADMIN')
        self.assertEqual((r.status_code, r.data['account_status']), (201, 'PENDING'))
        u = User.objects.get(username='worker01')
        self.assertEqual((u.role, u.is_active, u.phone), (None, False, None))

    # V02 같은 아이디 → 409, 행 추가 없음
    def test_V02_duplicate(self):
        self.register()
        r = self.register()
        self.assertEqual((r.status_code, r.data['error_code']), (409, 'USERNAME_TAKEN'))
        self.assertEqual(User.objects.filter(username='worker01').count(), 1)
        chk = self.client.get('/api/auth/username-check/?username=worker01')
        self.assertFalse(chk.data['available'])

    def test_register_validation(self):
        r = self.register('AB')                                     # 형식
        self.assertEqual(r.status_code, 400)
        r = self.register(email='', phone='')                       # 둘 다 없음
        self.assertEqual(r.status_code, 400)
        self.assertIn('phone', r.data['fields'])

    # V03 승인 전 로그인 → 403 ACCOUNT_PENDING / 틀린 비번은 401
    def test_V03_pending_login(self):
        self.register()
        self.assertEqual(self.login('worker01').data['error_code'], 'ACCOUNT_PENDING')
        r = self.login('worker01', 'wrong')
        self.assertEqual((r.status_code, r.data['error_code']), (401, 'INVALID_CREDENTIALS'))
        r = self.login('nobody')
        self.assertEqual(r.status_code, 401)

    # V04 ADMIN 승인 → ACTIVE, approved_by 기록 / V05 로그인 200, refresh 쿠키 HttpOnly
    def test_V04_V05_approve_login(self):
        uid = self.register().data['id']
        r = self.approve(uid)
        self.assertEqual((r.status_code, r.data['account_status'], r.data['role']), (200, 'ACTIVE', 'OPERATOR'))
        u = User.objects.get(pk=uid)
        self.assertEqual(u.approved_by.username, 'admin')
        self.assertTrue(u.is_active)
        r = self.login('worker01')
        self.assertEqual((r.status_code, r.data['user']['role'], r.data['expires_in']), (200, 'OPERATOR', 900))
        self.assertTrue(r.cookies['refresh']['httponly'])

    def test_approve_without_role(self):
        uid = self.register().data['id']
        r = self.as_admin().patch(f'/api/users/{uid}/', {'account_status': 'ACTIVE'}, format='json')
        self.assertEqual(r.status_code, 400)

    # V06 로그아웃 뒤 refresh 재사용 → 401
    def test_V06_logout_then_refresh(self):
        c = APIClient()
        self.login('admin', client=c)
        old = c.cookies['refresh'].value
        self.assertEqual(c.post('/api/auth/refresh/').status_code, 200)       # 회전
        c.cookies['refresh'] = old                                           # 회전 전 것 재사용
        self.assertEqual(c.post('/api/auth/refresh/').status_code, 401)
        self.login('admin', client=c)
        self.assertEqual(c.post('/api/auth/logout/').status_code, 204)
        self.assertEqual(c.post('/api/auth/refresh/').status_code, 401)

    # V07 OPERATOR 토큰으로 API-06 → 403 / 토큰 없음 → 401
    def test_V07_operator_cannot_list_users(self):
        uid = self.register().data['id']
        self.approve(uid)
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION='Bearer ' + self.login('worker01').data['access'])
        r = c.get('/api/users/')
        self.assertEqual((r.status_code, r.data['error_code']), (403, 'PERMISSION_DENIED'))
        self.assertEqual(APIClient().get('/api/users/').status_code, 401)
        # 반대로 ADMIN은 검사 API 403
        self.assertEqual(self.as_admin().get('/api/inspections/today/').status_code, 403)
        # 목록에 비밀번호 없음
        self.assertNotIn('password', self.as_admin().get('/api/users/?status=ALL').data['results'][0])

    # V08 비활성화 → 그 계정의 다음 API(남은 access) → 403 ACCOUNT_INACTIVE
    def test_V08_deactivate(self):
        uid = self.register().data['id']
        self.approve(uid)
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION='Bearer ' + self.login('worker01').data['access'])
        self.assertEqual(c.get('/api/inspections/today/').status_code, 200)
        self.as_admin().patch(f'/api/users/{uid}/', {'account_status': 'INACTIVE'}, format='json')
        r = c.get('/api/inspections/today/')
        self.assertEqual((r.status_code, r.data['error_code']), (403, 'ACCOUNT_INACTIVE'))
        self.assertIsNotNone(User.objects.get(pk=uid).deactivated_at)
        # 재활성화 → deactivated_at NULL
        self.as_admin().patch(f'/api/users/{uid}/', {'account_status': 'ACTIVE'}, format='json')
        self.assertIsNone(User.objects.get(pk=uid).deactivated_at)

    # V30 역할 변경 200 / 자기 역할 변경 409
    def test_V30_role_change(self):
        uid = self.register().data['id']
        self.approve(uid)
        r = self.as_admin().patch(f'/api/users/{uid}/', {'role': 'QUALITY_MANAGER'}, format='json')
        self.assertEqual((r.status_code, r.data['role']), (200, 'QUALITY_MANAGER'))
        me = User.objects.get(username='admin').id
        r = self.as_admin().patch(f'/api/users/{me}/', {'role': 'OPERATOR'}, format='json')
        self.assertEqual((r.status_code, r.data['error_code']), (409, 'SELF_CHANGE_FORBIDDEN'))

    # V31 create_admin 계정 로그인 200
    def test_V31_admin_login(self):
        self.assertEqual(self.login('admin').data['user']['role'], 'ADMIN')

    # CSRF: refresh·logout은 X-CSRFToken 없으면 403
    def test_csrf_required(self):
        c = APIClient(enforce_csrf_checks=True)
        self.login('admin', client=c)
        self.assertEqual(c.post('/api/auth/refresh/').status_code, 403)
        c.cookies['csrftoken'] = 'a' * 32
        r = c.post('/api/auth/refresh/', HTTP_X_CSRFTOKEN='a' * 32)
        self.assertEqual(r.status_code, 200)
