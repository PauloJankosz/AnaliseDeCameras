"""Rastreamento por centroide: baseline clássico, não equivalente ao ByteTrack."""

from math import hypot

from .models import Track


class CentroidTracker:
    def __init__(self, max_distance=65.0, max_missing=10):
        if max_distance <= 0 or max_missing < 0:
            raise ValueError('Parâmetros de rastreamento inválidos')
        self.max_distance = max_distance
        self.max_missing = max_missing
        self.tracks: dict[int, Track] = {}
        self.next_id = 1

    def update(self, detections, frame_index):
        # Uma associação por distância por trilha/detecção; menores distâncias primeiro.
        options = []
        for tid, track in self.tracks.items():
            tx, ty = track.detection.center
            for j, item in enumerate(detections):
                x, y = item.center
                distance = hypot(tx - x, ty - y)
                if distance <= self.max_distance:
                    options.append((distance, tid, j))
        used_tracks = set()
        used_detections = set()
        for _, tid, j in sorted(options):
            if tid in used_tracks or j in used_detections:
                continue
            track = self.tracks[tid]
            track.detection = detections[j]
            track.last_frame = frame_index
            track.missing = 0
            track.hits += 1
            track.path.append(detections[j].foot)
            track.path = track.path[-64:]
            detections[j].track_id = tid
            used_tracks.add(tid)
            used_detections.add(j)
        for tid in list(self.tracks):
            if tid not in used_tracks:
                track = self.tracks[tid]
                track.missing += 1
                if track.missing > self.max_missing:
                    del self.tracks[tid]
        for j, item in enumerate(detections):
            if j in used_detections:
                continue
            tid = self.next_id
            self.next_id += 1
            item.track_id = tid
            self.tracks[tid] = Track(tid, item, frame_index, frame_index, path=[item.foot])
        return detections
