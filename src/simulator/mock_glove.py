import math
import time
from typing import Dict

from src.models import GloveFrame, RawSensorData, Vector3

G_TO_MS2 = 9.80665
SENSOR_NAMES = ("palm", "thumb", "index", "middle", "ring", "pinky")


class MockSensorReader:
    def __init__(
        self,
        calibration_samples: int = 75,
        click_interval_s: float = 2.0,
        click_duration_s: float = 0.25,
    ) -> None:
        self.calibration_samples = calibration_samples
        self.click_interval_s = click_interval_s
        self.click_duration_s = click_duration_s
        self._sample_count = 0
        self._start_time = 0.0
        self._opened = False
        self._bias = Vector3(0.01, -0.01, 0.005)

    def open(self) -> None:
        self._opened = True
        self.reset_calibration()

    def close(self) -> None:
        self._opened = False

    def __enter__(self) -> "MockSensorReader":
        self.open()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def reset_calibration(self) -> None:
        self._sample_count = 0
        self._start_time = time.perf_counter()

    def get_frame(self) -> GloveFrame:
        if not self._opened:
            raise RuntimeError("Call open() or use context manager before get_frame().")

        now = time.perf_counter()
        self._sample_count += 1
        is_cal = self._sample_count > self.calibration_samples

        if not is_cal:
            sensors = {
                name: RawSensorData(
                    gyro_raw=self._bias,
                    gyro_bias=Vector3(0.0, 0.0, 0.0),
                    acceleration=Vector3(G_TO_MS2, 0.0, 0.0),
                )
                for name in SENSOR_NAMES
            }
            return GloveFrame(timestamp=now, sensors=sensors, is_calibrated=False)

        t = now - self._start_time
        yaw_rate = 0.6 * math.cos(t)
        pitch_angle = 0.25 * math.sin(0.8 * t)
        pitch_rate = 0.25 * 0.8 * math.cos(0.8 * t)

        palm_gyro = Vector3(
            self._bias.x + yaw_rate,
            self._bias.y + pitch_rate,
            self._bias.z,
        )
        palm_acc = Vector3(
            G_TO_MS2 * math.cos(pitch_angle),
            0.0,
            G_TO_MS2 * math.sin(pitch_angle),
        )

        sensors: Dict[str, RawSensorData] = {
            name: RawSensorData(
                gyro_raw=palm_gyro,
                gyro_bias=self._bias,
                acceleration=palm_acc,
            )
            for name in SENSOR_NAMES
        }

        phase = t % self.click_interval_s
        if phase < self.click_duration_s:
            u = phase / self.click_duration_s
            flex_angle = (math.pi / 3.0) * math.sin(math.pi * u)
            flex_rate = (math.pi / 3.0) * (math.pi / self.click_duration_s) * math.cos(math.pi * u)
        else:
            flex_angle = 0.0
            flex_rate = 0.0

        total_pitch = pitch_angle + flex_angle
        sensors["index"] = RawSensorData(
            gyro_raw=Vector3(palm_gyro.x, palm_gyro.y + flex_rate, palm_gyro.z),
            gyro_bias=self._bias,
            acceleration=Vector3(
                G_TO_MS2 * math.cos(total_pitch),
                0.0,
                G_TO_MS2 * math.sin(total_pitch),
            ),
        )

        return GloveFrame(timestamp=now, sensors=sensors, is_calibrated=True)