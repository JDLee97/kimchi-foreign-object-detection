"""
[STEP 1 · 3회차] app_user
근거: 03 테이블명세서 1절(컬럼·제약), 9절 'Django 기본 User와 맞추기'(다시 정의할 필드 3개)
"""
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q


class Role(models.TextChoices):            # 03_01 3.2절 허용값
    OPERATOR = 'OPERATOR'
    QUALITY_MANAGER = 'QUALITY_MANAGER'
    ADMIN = 'ADMIN'


class AccountStatus(models.TextChoices):   # 03_01 3.2절 허용값
    PENDING = 'PENDING'
    ACTIVE = 'ACTIVE'
    INACTIVE = 'INACTIVE'


class User(AbstractUser):
    # 03 9절 표: AbstractUser 기본과 명세가 다른 3개
    is_active = models.BooleanField(default=False)
    email = models.EmailField(max_length=254, null=True, blank=True)
    date_joined = None

    # 03 1절 표: 새로 만드는 필드
    name = models.CharField(max_length=50)
    phone = models.CharField(max_length=20, null=True, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices, null=True, blank=True)
    account_status = models.CharField(max_length=10, choices=AccountStatus.choices,
                                      default=AccountStatus.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    approved_by = models.ForeignKey('self', on_delete=models.PROTECT, null=True, blank=True,
                                    related_name='+')
    approved_at = models.DateTimeField(null=True, blank=True)
    deactivated_at = models.DateTimeField(null=True, blank=True)
    # [문서-S1-01] AbstractUser가 last_login, is_superuser, first_name, last_name, is_staff 컬럼과
    #              app_user_groups, app_user_user_permissions 연결 테이블을 자동으로 만든다.
    #              03 1절·03_01 9절에 "함께 생김, 쓰지 않음"이라고만 있고 02_03 물리ERD·06_01 D01 기대값에는 없다.
    #              특히 연결 테이블 2개는 app_user.id를 FK로 가리키는데 어디에도 안 나온다.

    class Meta:
        db_table = 'app_user'
        # [문서-S1-09] 인덱스·제약 이름은 Django가 필수로 요구하는데 문서에 이름 규칙이 없어 '테이블_내용'으로 붙임
        indexes = [models.Index(fields=['account_status'], name='app_user_status_idx')]
        constraints = [
            models.CheckConstraint(condition=Q(role__isnull=True) | Q(role__in=Role.values),
                                   name='app_user_role_valid'),
            models.CheckConstraint(condition=Q(account_status__in=AccountStatus.values),
                                   name='app_user_status_valid'),
            models.CheckConstraint(condition=~Q(account_status='ACTIVE') | Q(role__isnull=False),
                                   name='app_user_active_has_role'),
            models.CheckConstraint(
                condition=(Q(approved_by__isnull=True) & Q(approved_at__isnull=True))
                | (Q(approved_by__isnull=False) & Q(approved_at__isnull=False)),
                name='app_user_approved_pair'),
        ]
