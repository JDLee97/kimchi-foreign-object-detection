"""
[V25] 실제 모델 파일 확인 (ai-server 가상환경에서 실행, Django 불필요)
- 모델 파일(main.WEIGHTS 또는 MODEL_PATH)이 없으면 건너뜀
- 실행: cd ai-server && .venv/bin/python -m unittest -v test_model
"""
import json
import unittest
from pathlib import Path

from PIL import Image

import main

FIXTURE = Path(__file__).resolve().parent.parent / 'backend' / 'inspections' / 'fixtures' / 'ai_model_initial.json'


@unittest.skipUnless(main.WEIGHTS.exists(), f'모델 파일 없음: {main.WEIGHTS}')
class RealModelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        main.load_model()
        cls.model = main.state['model']

    # 모델의 클래스 번호·이름이 Django 판정 설정(fixture class_map)과 같아야 함
    def test_class_names_match_fixture(self):
        class_map = json.loads(FIXTURE.read_text(encoding='utf-8'))[0]['fields']['class_map']
        self.assertEqual({str(k): v for k, v in self.model.names.items()}, class_map)

    # yolo_detect 결과 모양: class_id는 정수, confidence는 0~1, bbox는 사진 안
    def test_detect_output_shape(self):
        im = Image.new('RGB', (640, 480), (120, 160, 90))
        dets, valid = main.yolo_detect(im)
        self.assertTrue(valid)
        for d in dets:
            self.assertIsInstance(d['class_id'], int)
            self.assertTrue(0 <= d['confidence'] <= 1)
            x1, y1, x2, y2 = d['bbox']
            self.assertTrue(0 <= x1 < x2 <= 640 and 0 <= y1 < y2 <= 480)


if __name__ == '__main__':
    unittest.main()
