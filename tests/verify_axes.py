import time
from src.sensors.reader import GloveSensorReader

with GloveSensorReader() as reader:
    print("Trzymaj rękawicę płasko i nieruchomo - trwa kalibracja")
    while True:
        frame = reader.get_frame()
        if not frame.is_calibrated:
            print(f"\rKalibracja: {reader.calibrator.progress * 100:5.1f}%", end="", flush=True)
            continue

        palm = frame.sensors["palm"]
        gx = palm.gyro_raw.x - palm.gyro_bias.x
        gy = palm.gyro_raw.y - palm.gyro_bias.y
        gz = palm.gyro_raw.z - palm.gyro_bias.z
        a = palm.acceleration

        print(
            f"\rPALM | Acc [m/s²]: X={a.x:+6.2f} Y={a.y:+6.2f} Z={a.z:+6.2f} | "
            f"Gyro clean [rad/s]: X={gx:+5.2f} Y={gy:+5.2f} Z={gz:+5.2f}   ",
            end="",
            flush=True,
        )
        time.sleep(0.02)
