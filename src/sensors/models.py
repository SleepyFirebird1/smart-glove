from dataclasses import dataclass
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
