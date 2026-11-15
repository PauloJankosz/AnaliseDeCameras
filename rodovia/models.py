from dataclasses import dataclass, field


@dataclass
class Detection:
    bbox: tuple[int, int, int, int]
    track_id: int | None = None

    @property
    def center(self) -> tuple[float, float]:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) / 2, (y1 + y2) / 2)

    @property
    def foot(self) -> tuple[float, float]:
        x1, _, x2, y2 = self.bbox
        return ((x1 + x2) / 2, float(y2))


@dataclass
class Track:
    id: int
    detection: Detection
    first_frame: int
    last_frame: int
    hits: int = 1
    missing: int = 0
    path: list[tuple[float, float]] = field(default_factory=list)
