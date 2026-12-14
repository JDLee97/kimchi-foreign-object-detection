"""
[STEP 3 · 5회차] 회원 입력 검증·응답 (03 테이블명세서 1절 '사용자 정보 정의서', 04 API-01·06·07)
"""
import re
from datetime import timezone as dt_tz

from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from .models import AccountStatus, Role, User

USERNAME_RE = re.compile(r'^[a-z0-9_]{4,30}$')     # 01 4절 FR-C01: 영문 소문자·숫자·밑줄 4~30자
PHONE_RE = re.compile(r'^0\d{1,2}-?\d{3,4}-?\d{4}$')


def check_username_format(value):
    if not USERNAME_RE.match(value):
        raise serializers.ValidationError('아이디는 영문 소문자·숫자·_ 4~30자입니다')
    return value


class RegisterSerializer(serializers.Serializer):
    """API-01. role·account_status 등 서버 값은 받지 않음(들어와도 무시)"""
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True)
    password_confirm = serializers.CharField(write_only=True)
    name = serializers.CharField(max_length=50)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, allow_null=True)
    email = serializers.CharField(max_length=254, required=False, allow_blank=True, allow_null=True)

    def validate_username(self, v):
        return check_username_format(v)

    def validate_name(self, v):
        if not v.strip():
            raise serializers.ValidationError('이름을 입력하세요')
        return v.strip()

    def validate_phone(self, v):
        if not v:
            return None                                   # 빈 문자열 → NULL
        if not PHONE_RE.match(v):
            raise serializers.ValidationError('연락처 형식이 올바르지 않습니다')
        return v

    def validate_email(self, v):
        if not v:
            return None
        return serializers.EmailField().run_validation(v)

    def validate(self, data):
        if data['password'] != data['password_confirm']:
            raise serializers.ValidationError({'password_confirm': '비밀번호가 일치하지 않습니다'})
        try:
            validate_password(data['password'])
        except Exception as e:
            raise serializers.ValidationError({'password': list(e.messages)})
        # 01 4절: 연락처·이메일 둘 중 하나 이상 (DB CHECK 없이 서버 검증만)
        # [문서-S3-01] 01 4절 바로 아래 '필수 조합은 TBD'와 부딪힘 → 윗줄 기준으로 짬
        if not data.get('phone') and not data.get('email'):
            raise serializers.ValidationError({'phone': '연락처와 이메일 중 하나는 입력하세요'})
        return data


class UTCDateTimeField(serializers.DateTimeField):
    def to_representation(self, value):
        return value.astimezone(dt_tz.utc).strftime('%Y-%m-%dT%H:%M:%SZ') if value else None


class UserRowSerializer(serializers.ModelSerializer):
    """API-06 한 행 = API-07 응답. 비밀번호 없음"""
    created_at = UTCDateTimeField()

    class Meta:
        model = User
        fields = ['id', 'username', 'name', 'phone', 'email', 'created_at', 'account_status', 'role']


class UserUpdateSerializer(serializers.Serializer):
    """API-07 요청"""
    account_status = serializers.ChoiceField(choices=AccountStatus.choices, required=False)
    role = serializers.ChoiceField(choices=Role.choices, required=False)

    def validate(self, data):
        if not data:
            raise serializers.ValidationError('바꿀 값이 없습니다')
        return data
