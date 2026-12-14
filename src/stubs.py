import logging
import math
from typing import Any, Dict, Optional

from src.models import ActionCommand, GestureType, GloveFrame, Vector3

logger = logging.getLogger(__name__)


def _angle_between_deg(a: Vector3, b: Vector3) -> float:
    na = math.sqrt(a.x * a.x + a.y * a.y + a.z * a.z)
    nb = math.sqrt(b.x * b.x + b.y * b.y + b.z * b.z)
    if na == 0.0 or nb == 0.0:
        return 0.0
    cos_val = max(-1.0, min(1.0, (a.x * b.x + a.y * b.y + a.z * b.z) / (na * nb)))
    return math.degrees(math.acos(cos_val))


class StubKinematics:
    def __init__(self, config: Dict[str, Any]) -> None:
        cfg = config.get("kinematics", {})
        self.sens_x = cfg.get("sensitivity_x", 600.0)
        self.sens_y = cfg.get("sensitivity_y", 600.0)
        self.invert_x = cfg.get("invert_x", -1)
        self.invert_y = cfg.get("invert_y", 1)
        self.deadzone = cfg.get("deadzone_rads", 0.03)
        self.click_threshold = cfg.get("click_angle_deg", 45.0)
        self._prev_ts: Optional[float] = None
        self._clicked = False

    def process_frame(self, frame: GloveFrame) -> ActionCommand:
        if not frame.is_calibrated:
            self._prev_ts = None
            return ActionCommand()

        palm = frame.sensors["palm"]
        index = frame.sensors["index"]

        dx, dy = 0, 0
        if self._prev_ts is not None:
            dt = frame.timestamp - self._prev_ts
            if dt > 0.0:
                gx = palm.gyro_raw.x - palm.gyro_bias.x
                gy = palm.gyro_raw.y - palm.gyro_bias.y
                if abs(gx) >= self.deadzone:
                    dx = int(gx * dt * self.sens_x * self.invert_x)
                if abs(gy) >= self.deadzone:
                    dy = int(gy * dt * self.sens_y * self.invert_y)
        self._prev_ts = frame.timestamp

        flex_deg = _angle_between_deg(palm.acceleration, index.acceleration)
        gesture = GestureType.NONE
        if flex_deg >= self.click_threshold and not self._clicked:
            gesture = GestureType.LEFT_CLICK
            self._clicked = True
        elif flex_deg < self.click_threshold * 0.6:
            self._clicked = False

        return ActionCommand(dx=dx, dy=dy, gesture=gesture)

    def reset(self) -> None:
        self._prev_ts = None
        self._clicked = False


class ConsoleHID:
    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config

    def execute_action(self, command: ActionCommand) -> None:
        if command.dx != 0 or command.dy != 0 or command.gesture != GestureType.NONE:
            logger.info("HID -> dx=%4d dy=%4d gesture=%s", command.dx, command.dy, command.gesture.value)

    def close(self) -> None:
        logger.info("HID closed cleanly.")