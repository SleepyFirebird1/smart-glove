import csv
import math
import time
from dataclasses import dataclass
from typing import Dict, Iterator, List, Optional, Tuple

import numpy as np

from src.models import GloveFrame, RawSensorData, Vector3
from src.sensors.calibration import GyroBiasCalibrator

G_TO_MS2 = 9.80665
DEG_TO_RAD = math.pi / 180.0

# Mapowanie numerów pinów na nazwy palców
DEFAULT_SENSOR_PINS: Dict[str, int] = {
    "palm": 17,    # kanał 0
    "thumb": 27,   # kanał 1
    "index": 22,   # kanał 2
    "middle": 23,  # kanał 3
    "ring": 24,    # kanał 4
    "pinky": 25,   # kanał 5
}

# Domyślna macierz rotacji montażowej:
# PCB (+Z=góra, -Y=przód, +X=lewo) -> prawoskrętny układ docelowy (+X=góra, +Y=prawo, +Z=przód)
DEFAULT_MOUNT_ROTATION = np.array(
    [
        [0.0, 0.0, 1.0],
        [-1.0, 0.0, 0.0],
        [0.0, -1.0, 0.0],
    ],
    dtype=np.float64,
)

def validate_rotation_matrix(R: np.ndarray, name: str) -> np.ndarray:
    """Sprawdza, czy macierz należy do SO(3): ortogonalna i prawoskrętna (det = +1)."""
    mat = np.asarray(R, dtype=np.float64)
    if mat.shape != (3, 3):
        raise ValueError(f"Macierz rotacji '{name}' musi mieć wymiar 3x3.")
    det = float(np.linalg.det(mat))
    if not math.isclose(det, 1.0, abs_tol=1e-5):
        raise ValueError(
            f"Macierz rotacji '{name}' ma det={det:.4f} (wymagane +1 dla układu prawoskrętnego)."
        )
    if not np.allclose(mat @ mat.T, np.eye(3), atol=1e-5):
        raise ValueError(f"Macierz rotacji '{name}' nie jest ortogonalna.")
    return mat

