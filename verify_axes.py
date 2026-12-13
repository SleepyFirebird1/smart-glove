import time
from src.sensors.reader import GloveSensorReader


def print_sensors_table(frame, sensor_names, title: str) -> None:
    # Czyści ekran terminala i ustawia kursor w lewym górnym rogu,
    # dzięki czemu tabela stoi w miejscu jak dashboard i nic się nie nakłada.
    print("\033[2J\033[H", end="")
    print(f"=== {title} ===\n")
    print("CZUJNIK |    Acc [m/s²] (X / Y / Z)    |   Gyro [rad/s] (X / Y / Z)")
    print("-" * 69)

    for name in sensor_names:
        s = frame.sensors[name]
        a = s.acceleration
        gx = s.gyro_raw.x - s.gyro_bias.x
        gy = s.gyro_raw.y - s.gyro_bias.y
        gz = s.gyro_raw.z - s.gyro_bias.z

        print(
            f"{name.upper():<7} | "
            f"{a.x:+7.2f}   {a.y:+7.2f}   {a.z:+7.2f}  | "
            f"{gx:+7.2f}   {gy:+7.2f}   {gz:+7.2f}"
        )

    print("\n(Naciśnij Ctrl+C, aby przejść dalej lub zakończyć)")


def main() -> None:
    with GloveSensorReader() as reader:
        print("Trzymaj rękawicę płasko i nieruchomo - trwa kalibracja...")

        # 1. Etap kalibracji startowej
        while True:
            frame = reader.get_frame()
            if frame.is_calibrated:
                break
            print(f"\rKalibracja: {reader.calibrator.progress * 100:5.1f}%", end="", flush=True)
            time.sleep(0.02)

        print("\nKalibracja zakończona!")
        input("Naciśnij Enter, aby rozpocząć TESTY 1-3 (tylko dłoń - PALM)...")

        # 2. Testy 1-3: sama dłoń (przerwij Ctrl+C gdy sprawdzisz)
        try:
            while True:
                frame = reader.get_frame()
                print_sensors_table(frame, ["palm"], "TESTY 1-3: DŁOŃ (PALM)")
                time.sleep(0.2)
        except KeyboardInterrupt:
            pass

        input("\nNaciśnij Enter, aby rozpocząć TESTY 4-5 (wszystkie 6 czujników)...")

        # 3. Testy 4-5: wszystkie 6 czujników naraz (przerwij Ctrl+C na koniec)
        try:
            while True:
                frame = reader.get_frame()
                print_sensors_table(
                    frame,
                    list(reader.sensor_pins.keys()),
                    "TESTY 4-5: WSZYSTKIE CZUJNIKI (DŁOŃ + PALCE)",
                )
                time.sleep(0.2)
        except KeyboardInterrupt:
            print("\nZakończono testy.")


if __name__ == "__main__":
    main()
