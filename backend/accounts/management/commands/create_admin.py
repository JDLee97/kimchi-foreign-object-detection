"""
[STEP 1 · 3회차] 첫 ADMIN 계정 만들기
근거: 03 테이블명세서 1절 '첫 ADMIN 계정 (제안)', 03_01 4.2절, 06 V31
넣는 값: account_status ACTIVE, role ADMIN, is_active true, approved_by·approved_at NULL,
        is_staff·is_superuser false
[문서-S1-06] 아이디·비밀번호를 어떻게 입력받는지는 문서에 없음 → 명령 인자로 받게 함
사용: python manage.py create_admin --username admin --name 관리자 --email admin@example.com --password 'Kimchi!2345'
"""
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email

from accounts.models import User


class Command(BaseCommand):
    help = '첫 ADMIN 계정 생성'

    def add_arguments(self, parser):
        parser.add_argument('--username', required=True)
        parser.add_argument('--name', required=True)
        parser.add_argument('--email', required=True)
        parser.add_argument('--password', required=True)

    def handle(self, *args, **opt):
        if User.objects.filter(username=opt['username']).exists():
            raise CommandError('이미 있는 아이디입니다')
        try:
            validate_email(opt['email'])
        except ValidationError:
            raise CommandError('이메일 형식이 올바르지 않습니다')
        user = User(username=opt['username'], name=opt['name'], email=opt['email'], role='ADMIN',
                    account_status='ACTIVE', is_active=True, is_staff=False, is_superuser=False)
        user.set_password(opt['password'])
        user.save()
        self.stdout.write(f'ADMIN 생성 완료: {user.username}')
