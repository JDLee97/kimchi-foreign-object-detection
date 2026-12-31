"""[STEP 4] 화면 연결 중 발견한 코드 문제 회귀 테스트"""
from rest_framework.test import APITestCase


class RefreshWithoutCookieTest(APITestCase):
    def test_refresh_without_cookie_is_401_not_500(self):
        # 로그아웃 후 화면을 열면 refresh 쿠키가 없음 → 500이 아니라 401이어야 함
        r = self.client.post('/api/auth/refresh/')
        self.assertEqual((r.status_code, r.data['error_code']), (401, 'TOKEN_INVALID'))
        self.assertEqual(self.client.post('/api/auth/logout/').status_code, 204)

    def test_pages_render(self):
        for url in ['/login/', '/signup/', '/inspect/photo/', '/inspect/live/', '/inspect/today/', '/manage/users/',
                    '/manage/dashboard/', '/manage/operations/', '/manage/models/']:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            self.assertIn('csrftoken', r.cookies, url)

    def test_ready_page_removed(self):
        self.assertEqual(self.client.get('/ready/').status_code, 404)
