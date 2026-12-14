from dataclasses import dataclass
from enum import Enum
from typing import Dict


@dataclass(frozen=True)
class Vector3:
    x: float
    y: float
    z: float


@dataclass(frozen=True)
class RawSensorData:
    gyro_raw: Vector3      # Surowa prędkość kątowa [rad/s] (przed odjęciem biasu)
    gyro_bias: Vector3     # Offset spoczynkowy wyznaczony przy starcie [rad/s]
    acceleration: Vector3  # Skalibrowane przyspieszenie liniowe [m/s^2]


@dataclass(frozen=True)
class GloveFrame:
    timestamp: float                    # time.perf_counter() [s]
    sensors: Dict[str, RawSensorData]   # 'palm', 'thumb', 'index', 'middle', 'ring', 'pinky'
    is_calibrated: bool = True          # False podczas zbierania próbek kalibracyjnych

class GestureType(Enum):
    NONE = "none"
    LEFT_CLICK = "left_click"
    RIGHT_CLICK = "right_click"
    DOUBLE_CLICK = "double_click"
    DRAG_START = "drag_start"
    DRAG_END = "drag_end"
    SCROLL_UP = "scroll_up"
    SCROLL_DOWN = "scroll_down"


@dataclass(frozen=True)
class ActionCommand:
    dx: int = 0
    dy: int = 0
    gesture: GestureType = GestureType.NONE
