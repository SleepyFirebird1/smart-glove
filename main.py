import argparse
import logging
import time
from typing import Any, Dict, Optional

import yaml

from src.sensors.reader import CSVGloveReader, GloveSensorReader, SensorHardwareConfig
from src.simulator.mock_glove import MockSensorReader
from src.stubs import ConsoleHID, StubKinematics
from src.hid import HIDController, PCSocketController

logger = logging.getLogger(__name__)


def load_config(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError("Invalid config.yaml structure")
    return data


def build_hardware_reader(config: Dict[str, Any]) -> GloveSensorReader:
    s_cfg = config.get("sensors", {})
    hw_cfg = SensorHardwareConfig(
        gyro_full_scale_dps=s_cfg.get("gyro_full_scale_dps", 1000),
        accel_full_scale_g=s_cfg.get("accel_full_scale_g", 4),
        dlpf_enabled=s_cfg.get("dlpf_enabled", True),
        gyro_dlpf_mode=s_cfg.get("gyro_dlpf_mode", 5),
        accel_dlpf_mode=s_cfg.get("accel_dlpf_mode", 5),
        calibration_samples=s_cfg.get("calibration_samples", 75),
        i2c_addr_active=s_cfg.get("i2c_addr_active", 0x68),
        gpio_chip=s_cfg.get("gpio_chip", 0),
    )
    return GloveSensorReader(sensor_pins=s_cfg.get("ado_pins"), config=hw_cfg)


def build_sim_reader(config: Dict[str, Any]) -> MockSensorReader:
    sim_cfg = config.get("simulator", {})
    return MockSensorReader(
        calibration_samples=sim_cfg.get("calibration_samples", 75),
        click_interval_s=sim_cfg.get("click_interval_s", 2.0),
        click_duration_s=sim_cfg.get("click_duration_s", 0.25),
    )

def build_hid(config: Dict[str, Any], args: argparse.Namespace):
    hid_cfg = config.get("hid", {})
    mode = args.hid or hid_cfg.get("mode", "socket")
    dry_run = args.dry_run or hid_cfg.get("dry_run", False)

    if mode == "console" or (dry_run and not args.hid):
        return ConsoleHID(config)
    if mode == "socket":
        target_ip = args.target_ip or hid_cfg.get("target_ip", "127.0.0.1")
        port = hid_cfg.get("port", 5005)
        return PCSocketController(targetIp=target_ip, port=port, dryRun=dry_run)
    if mode == "usb":
        return HIDController(
            devicePath=hid_cfg.get("device_path", "/dev/hidg0"),
            dryRun=dry_run,
            scrollStep=hid_cfg.get("scroll_step", 3),
        )
    raise ValueError(f"Unsupported HID mode: {mode}")

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Smart Glove HID Controller")
    parser.add_argument("--simulate", action="store_true", help="Run with mock IMU generator")
    parser.add_argument("--cal-csv", type=str, default=None, help="Static CSV file used for pre-calibration")
    parser.add_argument("--csv", type=str, default=None, help="Replay recorded CSV file")
    parser.add_argument("--dry-run", action="store_true", help="Log HID actions without sending")
    parser.add_argument("--config", default="config.yaml", help="Path to config file")
    parser.add_argument("--hid", choices=("console", "socket", "usb"), default=None, help="Override HID backend")
    parser.add_argument("--target-ip", type=str, default=None, help="Override PC IP for socket HID mode")
    return parser.parse_args()


def run_csv_mode(
    csv_path: str,
    config: Dict[str, Any],
    engine: StubKinematics,
    hid: ConsoleHID,
    cal_csv: Optional[str] = None,
) -> None:
    cal_samples = config.get("sensors", {}).get("calibration_samples", 75)
    reader = CSVGloveReader(csv_path=csv_path, calibration_samples=cal_samples)

    if cal_csv:
        cal_reader = CSVGloveReader(csv_path=cal_csv, calibration_samples=cal_samples)
        for frame in cal_reader.stream_frames():
            if frame.is_calibrated:
                break
        if not cal_reader.calibrator.is_calibrated:
            logger.warning("Calibration file %s did not reach %d static frames.", cal_csv, cal_samples)
        reader.calibrator = cal_reader.calibrator

    logger.info("Replaying CSV: %s", csv_path)
    total = 0
    calibrated = 0
    for frame in reader.stream_frames():
        total += 1
        if frame.is_calibrated:
            calibrated += 1
        command = engine.process_frame(frame)
        hid.execute_action(command)

    logger.info("CSV finished: %d/%d calibrated frames.", calibrated, total)
    if calibrated == 0:
        logger.warning(
            "No calibrated frames (rejected=%d). Pass --cal-csv samples/01_stol_nieruchomo.csv for moving recordings.",
            reader.calibrator.rejected_frames,
        )


def run_live_mode(reader, target_hz: int, engine: StubKinematics, hid: ConsoleHID) -> None:
    period_s = 1.0 / target_hz
    with reader:
        logger.info("Pipeline started (target=%d Hz)", target_hz)
        while True:
            loop_start = time.perf_counter()
            frame = reader.get_frame()
            command = engine.process_frame(frame)
            hid.execute_action(command)

            sleep_s = period_s - (time.perf_counter() - loop_start)
            if sleep_s > 0:
                time.sleep(sleep_s)


def main() -> None:
    args = parse_args()
    config = load_config(args.config)

    log_level = config.get("app", {}).get("log_level", "INFO")
    logging.basicConfig(
        level=getattr(logging, log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    target_hz = config.get("app", {}).get("target_hz", 60)
    engine = StubKinematics(config)
    engine.reset()

    if args.hid is None and (args.simulate or args.csv):
        hid = ConsoleHID(config)
    else:
        hid = build_hid(config, args)

    try:
        if args.csv:
            run_csv_mode(args.csv, config, engine, hid, cal_csv=args.cal_csv)
        else:
            reader = build_sim_reader(config) if args.simulate else build_hardware_reader(config)
            run_live_mode(reader, target_hz, engine, hid)
    except KeyboardInterrupt:
        logger.info("Stopping...")
    finally:
        hid.close()


if __name__ == "__main__":
    main()