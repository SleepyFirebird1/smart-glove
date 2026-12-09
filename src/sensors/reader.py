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