import json
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import cv2

BASE_URL = 'http://200.144.30.103:8084'
CAMERAS_CACHE = Path('config/cameras_der.json')
ACTIVE = 1


def fetch_cameras(timeout=90, cache=CAMERAS_CACHE):
    try:
        with urlopen(f'{BASE_URL}/api/cameras', timeout=timeout) as response:
            cameras = json.load(response)
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        if cache.exists():
            print(f'Servidor indisponível ({exc}). Usando a lista salva em {cache}.')
            return json.loads(cache.read_text(encoding='utf-8'))
        raise RuntimeError(f'Não foi possível obter a lista de câmeras: {exc}') from exc
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(cameras, ensure_ascii=False, indent=2), encoding='utf-8')
    return cameras


def load_cameras(refresh=False, cache=CAMERAS_CACHE):
    if refresh or not cache.exists():
        return fetch_cameras(cache=cache)
    return json.loads(cache.read_text(encoding='utf-8'))


def find_camera(camera_id, cache=CAMERAS_CACHE):
    if not cache.exists():
        return None
    cameras = json.loads(cache.read_text(encoding='utf-8'))
    return next((c for c in cameras if c['id'] == int(camera_id)), None)


def hls_url(camera_id):
    return f'{BASE_URL}/hls/cam_{int(camera_id)}/stream.m3u8'


def resolve_source(source):
    source = str(source)
    if source.isdigit():
        return hls_url(source)
    if '://' not in source and not Path(source).exists():
        raise FileNotFoundError(f'Arquivo não encontrado: {source}')
    return source


def is_live(source):
    return '://' in str(source)


def open_capture(source, attempts=3, wait_s=5):
    for attempt in range(1, attempts + 1):
        if is_live(source):
            cap = cv2.VideoCapture(source, cv2.CAP_FFMPEG)
        else:
            cap = cv2.VideoCapture(source)
        if cap.isOpened():
            return cap
        cap.release()
        if attempt < attempts:
            print(f'Falha ao abrir {source} (tentativa {attempt} de {attempts}).')
            time.sleep(wait_s)
    raise RuntimeError(f'Não foi possível abrir a fonte: {source}')


class VideoSource:
    def __init__(self, source, reconnect_attempts=3):
        self.source = resolve_source(source)
        self.live = is_live(self.source)
        self.reconnect_attempts = reconnect_attempts
        self.cap = open_capture(self.source)
        self.reconnections = 0
        self.time_ms = None
        self._offset_ms = 0.0

    @property
    def fps(self):
        fps = self.cap.get(cv2.CAP_PROP_FPS)
        return fps if 1 <= fps <= 120 else 30.0

    @property
    def size(self):
        return (int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))

    def read(self):
        ok, frame = self.cap.read()
        if not ok:
            if not self._reconnect():
                return None
            ok, frame = self.cap.read()
            if not ok:
                return None
        self._update_time()
        return frame

    def _reconnect(self):
        if not self.live or self.reconnections >= self.reconnect_attempts:
            return False
        self.reconnections += 1
        print(f'Stream interrompido. Reconectando ({self.reconnections} de {self.reconnect_attempts}).')
        self.cap.release()
        try:
            self.cap = open_capture(self.source)
        except RuntimeError:
            return False
        return True

    def _update_time(self):
        pos = self.cap.get(cv2.CAP_PROP_POS_MSEC)
        t = pos + self._offset_ms
        if self.time_ms is not None and t <= self.time_ms:
            self._offset_ms = self.time_ms + 1000 / self.fps - pos
            t = pos + self._offset_ms
        self.time_ms = t

    def release(self):
        self.cap.release()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.release()
