from typing import Dict, Iterable, List
import numpy as np

from src.models import Vector3


class GyroBiasCalibrator:
    """
    Etap I kalibracji: wyznaczanie statycznego biasu żyroskopu [rad/s]
    w układzie współrzędnych po nałożeniu macierzy rotacji montażowej.
    """

    def __init__(
        self,
        sensor_names: Iterable[str],
        num_samples: int = 100,
        max_motion_rad_s: float = 0.35,
    ) -> None:
        self.sensor_names: List[str] = list(sensor_names)
        self.num_samples: int = num_samples
        # Ok. 20 deg/s – odrzuca ramki z przypadkowym poruszeniem dłoni (jak w próbkach 131-137)
        self.max_motion_rad_s: float = max_motion_rad_s
        self.reset()

    def reset(self) -> None:
        self._samples: Dict[str, List[np.ndarray]] = {n: [] for n in self.sensor_names}
        self._biases: Dict[str, Vector3] = {
            n: Vector3(0.0, 0.0, 0.0) for n in self.sensor_names
        }
        self.is_calibrated: bool = False
        self.rejected_frames: int = 0

    @property
    def progress(self) -> float:
        if not self.sensor_names:
            return 1.0
        collected = len(self._samples[self.sensor_names[0]])
        return min(1.0, collected / self.num_samples)

    def update(self, rotated_gyros: Dict[str, np.ndarray]) -> bool:
        """
        Dodaje ramkę pomiarów (w rad/s, już po rotacji montażowej).
        Zwraca True, gdy kalibracja została zakończona.
        """
        if self.is_calibrated:
            return True

        # Wymagamy kompletu czujników i braku gwałtownego ruchu
        if any(name not in rotated_gyros for name in self.sensor_names):
            return False

        for name in self.sensor_names:
            if float(np.linalg.norm(rotated_gyros[name])) > self.max_motion_rad_s:
                self.rejected_frames += 1
                return False

        for name in self.sensor_names:
            self._samples[name].append(rotated_gyros[name])

        if len(self._samples[self.sensor_names[0]]) >= self.num_samples:
            for name in self.sensor_names:
                mean_vec = np.mean(np.vstack(self._samples[name]), axis=0)
                self._biases[name] = Vector3(
                    float(mean_vec[0]),
                    float(mean_vec[1]),
                    float(mean_vec[2]),
                )
            self.is_calibrated = True

        return self.is_calibrated

    def get_bias(self, sensor_name: str) -> Vector3:
        return self._biases[sensor_name]
