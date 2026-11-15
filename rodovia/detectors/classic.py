"""Detecção clássica por fundo MOG2, morfologia e contornos."""

import cv2
import numpy as np

from ..models import Detection


class ClassicDetector:
    def __init__(self, min_area=150, max_area=100000, warmup=30,
                 history=450, var_threshold=32, open_size=3, close_size=7,
                 roi_polygon=None):
        if min_area <= 0 or max_area <= min_area:
            raise ValueError('Áreas mínima/máxima inválidas')
        if warmup < 0 or history < 1:
            raise ValueError('Warmup/histórico inválidos')
        self.min_area = min_area
        self.max_area = max_area
        self.warmup = warmup
        self.bg = cv2.createBackgroundSubtractorMOG2(
            history=history, varThreshold=var_threshold, detectShadows=True)
        self.open_kernel = cv2.getStructuringElement(
            cv2.MORPH_ELLIPSE, (open_size | 1, open_size | 1))
        self.close_kernel = cv2.getStructuringElement(
            cv2.MORPH_ELLIPSE, (close_size | 1, close_size | 1))
        self.roi_polygon = roi_polygon
        self._roi_mask = None
        self._roi_shape = None
        self.frames_seen = 0
        self.last_mask = None

    def _build_roi_mask(self, shape):
        if self.roi_polygon is None:
            return None
        if self._roi_shape != shape:
            mask = np.zeros(shape, dtype=np.uint8)
            polygon = np.asarray(self.roi_polygon, dtype=np.int32)
            if polygon.ndim != 2 or polygon.shape[0] < 3 or polygon.shape[1] != 2:
                raise ValueError('A região ROI deve ter pelo menos três pontos (x, y)')
            cv2.fillPoly(mask, [polygon], 255)
            self._roi_mask = mask
            self._roi_shape = shape
        return self._roi_mask

    def detect(self, frame):
        if frame is None or frame.ndim != 3:
            raise ValueError('O frame deve ser uma imagem BGR')
        self.frames_seen += 1
        mask = self.bg.apply(frame)
        # Com detectShadows=True, sombras são cinza (127); só objetos (255) permanecem.
        _, mask = cv2.threshold(mask, 200, 255, cv2.THRESH_BINARY)
        roi = self._build_roi_mask(frame.shape[:2])
        if roi is not None:
            mask = cv2.bitwise_and(mask, roi)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self.open_kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self.close_kernel)
        if roi is not None:
            mask = cv2.bitwise_and(mask, roi)
        self.last_mask = mask
        if self.frames_seen <= self.warmup:
            return []
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        found = []
        for contour in contours:
            area = cv2.contourArea(contour)
            if not self.min_area <= area <= self.max_area:
                continue
            x, y, w, h = cv2.boundingRect(contour)
            if w < 6 or h < 6:
                continue
            found.append(Detection((x, y, x + w, y + h)))
        return sorted(found, key=lambda d: (d.bbox[0], d.bbox[1]))
