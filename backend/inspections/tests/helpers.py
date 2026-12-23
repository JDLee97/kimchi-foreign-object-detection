import io
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from accounts.models import User

TMP_MEDIA = tempfile.mkdtemp(prefix='p0media_')


def img(name='sample.jpg', size=(640, 480), color=(200, 30, 30), fmt='JPEG'):
    buf = io.BytesIO()
    Image.new('RGB', size, color).save(buf, fmt)
    ctype = 'image/png' if fmt == 'PNG' else 'image/jpeg'
    return SimpleUploadedFile(name, buf.getvalue(), content_type=ctype)


def operator(username='worker01'):
    return User.objects.create(username=username, name='작업자', email=f'{username}@example.com', role='OPERATOR',
                               account_status='ACTIVE', is_active=True)
