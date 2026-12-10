from src.sensors.reader import CSVGloveReader

# Ścieżka do pliku CSV 
CSV_PATH = "logs/logs/01_stol_nieruchomo.csv"


def main() -> None:
    reader = CSVGloveReader(csv_path=CSV_PATH, calibration_samples=75)

    total_frames = 0
    calibrated_frames = 0
    printed_calibrated_sample = False

    for frame in reader.stream_frames():
        total_frames += 1

        if not frame.is_calibrated:
            # W trakcie kalibracji sprawdzamy tylko postęp
            if total_frames % 25 == 0:
                print(f"Kalibracja w toku... {reader.calibrator.progress * 100:.0f}%")
            continue

        calibrated_frames += 1

        # Wypisz jedną pełną ramkę zaraz po zakończeniu kalibracji
        if not printed_calibrated_sample:
            printed_calibrated_sample = True
            print(
                f"\n=== Kalibracja zakończona na ramce #{total_frames} "
                f"(t = {frame.timestamp:.3f} s, odrzucone klatki: {reader.calibrator.rejected_frames}) ===\n"
            )

            for name, data in frame.sensors.items():
                a = data.acceleration
                # Żyroskop po odjęciu biasu (w bezruchu powinno być blisko 0.00)
                gx_clean = data.gyro_raw.x - data.gyro_bias.x
                gy_clean = data.gyro_raw.y - data.gyro_bias.y
                gz_clean = data.gyro_raw.z - data.gyro_bias.z

                print(
                    f"{name:6s} | Acc [m/s²]: X={a.x:+6.2f} Y={a.y:+6.2f} Z={a.z:+6.2f} "
                    f"| Gyro clean [rad/s]: X={gx_clean:+5.2f} Y={gy_clean:+5.2f} Z={gz_clean:+5.2f} "
                    f"| Bias: ({data.gyro_bias.x:+.3f}, {data.gyro_bias.y:+.3f}, {data.gyro_bias.z:+.3f})"
                )

    print(f"\nPodsumowanie: przetworzono {total_frames} ramek (skalibrowanych: {calibrated_frames}).")


if __name__ == "__main__":
    main()
