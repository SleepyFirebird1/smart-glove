import time
from typing import List

from main import load_config
from src.models import ActionCommand, GestureType
from src.simulator.mock_glove import MockSensorReader
from src.stubs import StubKinematics


class RecordingHID:
    def __init__(self) -> None:
        self.actions: List[ActionCommand] = []
        self.closed = False

    def execute_action(self, command: ActionCommand) -> None:
        self.actions.append(command)

    def close(self) -> None:
        self.closed = True


def test_default_config_loads() -> None:
    cfg = load_config("config.yaml")
    assert "app" in cfg
    assert "sensors" in cfg
    assert "kinematics" in cfg
    assert "hid" in cfg


def test_mock_calibration_and_gestures() -> None:
    config = load_config("config.yaml")
    reader = MockSensorReader(calibration_samples=10, click_interval_s=0.1, click_duration_s=0.05)
    engine = StubKinematics(config)
    hid = RecordingHID()

    uncalibrated = 0
    with reader:
        for _ in range(30):
            frame = reader.get_frame()
            if not frame.is_calibrated:
                uncalibrated += 1
            hid.execute_action(engine.process_frame(frame))
            time.sleep(0.01)
    hid.close()

    assert uncalibrated == 10
    assert len(hid.actions) == 30
    assert hid.closed is True
    assert any(cmd.gesture == GestureType.LEFT_CLICK for cmd in hid.actions)