"""Detecção de veículos COCO por YOLO11 e associação de IDs pelo ByteTrack.

A Ultralytics é importada somente ao criar o modelo, para que os testes da
abordagem clássica continuem funcionando sem PyTorch instalado.
"""

from dataclasses import dataclass

import numpy as np

from ..models import Detection

# Índices COCO usados pelos pesos oficiais de detecção YOLO11.
VEHICLE_CLASSES = {2: 'carro', 3: 'moto', 5: 'onibus', 7: 'caminhao'}


@dataclass
class VehicleDetection(Detection):
    class_id: int = 0
    class_name: str = ''
    confidence: float = 0.0


def _numpy(value):
    if hasattr(value, 'detach'):
        value = value.detach()
    if hasattr(value, 'cpu'):
        value = value.cpu()
    if hasattr(value, 'numpy'):
        value = value.numpy()
    return np.asarray(value)


class YOLOByteTrackDetector:
    """Uma instância por vídeo: persist=True guarda estado de rastreamento."""

    def __init__(self, model_path='yolo11n.pt', conf=0.15, imgsz=640,
                 device=None, model=None):
        if not (0 < conf < 1):
            raise ValueError('conf deve estar estritamente entre 0 e 1')
        if not isinstance(imgsz, int) or imgsz < 32:
            raise ValueError('imgsz deve ser inteiro >= 32')
        if model is None:
            try:
                from ultralytics import YOLO
            except ImportError as exc:
                raise RuntimeError(
                    'Ultralytics não está instalada. Execute: '
                    'python -m pip install ultralytics'
                ) from exc
            model = YOLO(str(model_path))
        self.model = model
        self.model_path = str(model_path)
        self.conf = conf
        self.imgsz = imgsz
        self.device = device

    def detect(self, frame):
        height, width = frame.shape[:2]
        kwargs = {
            'persist': True, 'tracker': 'bytetrack.yaml',
            'classes': sorted(VEHICLE_CLASSES), 'conf': self.conf,
            'imgsz': self.imgsz, 'verbose': False,
        }
        if self.device is not None:
            kwargs['device'] = self.device
        results = self.model.track(frame, **kwargs)
        if not results:
            return []
        boxes = results[0].boxes
        if boxes is None or boxes.id is None:
            return []
        xyxy = _numpy(boxes.xyxy)
        ids = _numpy(boxes.id).reshape(-1)
        labels = _numpy(boxes.cls).reshape(-1)
        scores = _numpy(boxes.conf).reshape(-1)
        if not (len(xyxy) == len(ids) == len(labels) == len(scores)):
            raise RuntimeError('YOLO retornou tensores de detecção inconsistentes')
        detections = []
        for box, track_id, label, score in zip(xyxy, ids, labels, scores):
            class_id = int(label)
            if class_id not in VEHICLE_CLASSES:
                continue
            x1, y1, x2, y2 = (float(v) for v in box)
            # Os boxes são expressos em pixels, com limite superior exclusivo.
            x1 = max(0, min(width - 1, round(x1)))
            y1 = max(0, min(height - 1, round(y1)))
            x2 = max(0, min(width, round(x2)))
            y2 = max(0, min(height, round(y2)))
            if x2 <= x1 or y2 <= y1:
                continue
            detections.append(VehicleDetection(
                bbox=(x1, y1, x2, y2), track_id=int(track_id),
                class_id=class_id, class_name=VEHICLE_CLASSES[class_id],
                confidence=float(score),
            ))
        return detections
