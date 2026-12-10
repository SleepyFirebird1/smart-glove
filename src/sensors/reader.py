import csv
import math
import time
from dataclasses import dataclass
from typing import Dict, Iterator, Optional, Tuple

import numpy as np

from src.models import GloveFrame, RawSensorData, Vector3
from src.sensors.calibration import GyroBiasCalibrator

# Przeliczniki na jednostki SI wymagane przez moduł kinematics:
# czujniki ICM-20948 zwracają przyspieszenie w 'g' oraz obrót w stopniach/s,
# a my musimy oddać dalej m/s^2 i rad/s.
G_TO_MS2 = 9.80665
DEG_TO_RAD = math.pi / 180.0

# Mapowanie: nazwa części dłoni -> numer pinu GPIO podłączonego do AD0 danego czujnika.
# Kolejność dopasowana do naszych testów i kabli na Raspberry Pi.
DEFAULT_SENSOR_PINS: Dict[str, int] = {
    "palm": 17,    # kanał 0 - śródręcze
    "thumb": 27,   # kanał 1 - kciuk
    "index": 22,   # kanał 2 - wskazujący
    "middle": 23,  # kanał 3 - środkowy
    "ring": 24,    # kanał 4 - serdeczny
    "pinky": 25,   # kanał 5 - mały
}

# Macierz rotacji montażowej – obraca osie z płytki PCB na nasz wspólny układ dłoni.
# Płytka ma +Z do góry, -Y do przodu, +X w lewo.
# Po pomnożeniu przez tę macierz dostajemy prawoskrętny układ: +X góra, +Y prawo, +Z przód.
DEFAULT_MOUNT_ROTATION = np.array(
    [
        [0.0, 0.0, 1.0],   # nowy X = stary +Z
        [-1.0, 0.0, 0.0],  # nowy Y = stary -X
        [0.0, -1.0, 0.0],  # nowy Z = stary -Y
    ],
    dtype=np.float64,
)


def validate_rotation_matrix(R: np.ndarray, name: str) -> np.ndarray:
    """
    Taki bezpiecznik matematyczny przy starcie programu.
    Sprawdza, czy podana macierz obrotu na pewno jest poprawna (3x3, prawoskrętna
    i nie rozciąga wektorów). Chroni przed przypadkowym odbiciem lustrzanym osi,
    które zepsułoby później kwaterniony.
    """
    mat = np.asarray(R, dtype=np.float64)
    if mat.shape != (3, 3):
        raise ValueError(f"Macierz rotacji '{name}' musi mieć wymiar 3x3.")

    # Wyznacznik musi być równy +1 (gdyby wyszło -1, mamy układ lewoskrętny)
    det = float(np.linalg.det(mat))
    if not math.isclose(det, 1.0, abs_tol=1e-5):
        raise ValueError(
            f"Macierz rotacji '{name}' ma det={det:.4f} (wymagane +1 dla układu prawoskrętnego)."
        )

    # Sprawdzenie ortogonalności (R * R^T == macierz jednostkowa), czyli czy to czysty obrót
    if not np.allclose(mat @ mat.T, np.eye(3), atol=1e-5):
        raise ValueError(f"Macierz rotacji '{name}' nie jest ortogonalna.")

    return mat


@dataclass
class SensorHardwareConfig:
    """
    Kontener na ustawienia sprzętowe czujników, żeby nie przekazywać 8 osobnych
    parametrów do konstruktora. Wszystko w jednym miejscu.
    """
    # Podnosimy zakres żyroskopu z domyślnych 250 na 1000 deg/s,
    # bo przy szybkim zginaniu palca 250 deg/s się wysycało i ucinało wykres.
    gyro_full_scale_dps: int = 1000
    # Zapas dla akcelerometru przy szybkich ruchach (domyślne 2g bywało na styk)
    accel_full_scale_g: int = 4
    # Włączamy sprzętowy filtr dolnoprzepustowy w samym chipie – wycina drgania mechaniczne
    dlpf_enabled: bool = True
    gyro_dlpf_mode: int = 5
    accel_dlpf_mode: int = 5
    # Liczba próbek do kalibracji startowej (75 próbek to ok. 1.5–2 s przy 35–50 Hz;
    # po przyspieszeniu I2C do 400 kHz warto zwiększyć np. do 120–150).
    calibration_samples: int = 75
    # Adres I2C, pod którym aktualnie "odzywa się" wybrany pinem AD0 czujnik
    i2c_addr_active: int = 0x68
    # Numer kontrolera GPIO na Raspberry Pi (domyślnie 0)
    gpio_chip: int = 0


class GloveSensorReader:
    """
    Główna klasa od rozmowy z fizyczną rękawicą na Raspberry Pi.

    Przełącza po kolei 6 czujników ICM-20948 za pomocą pinów AD0, zczytuje surowe
    dane z akcelerometru i żyroskopu, przelicza je na jednostki SI, wyrównuje osie,
    pilnuje kalibracji na starcie i pakuje wszystko w gotową ramkę GloveFrame
    dla modułu kinematics.
    """

    def __init__(
        self,
        sensor_pins: Optional[Dict[str, int]] = None,
        mount_rotations: Optional[Dict[str, np.ndarray]] = None,
        config: Optional[SensorHardwareConfig] = None,
    ) -> None:
        # Jeśli nie podano własnych pinów ani konfiguracji, bierzemy domyślne
        self.sensor_pins: Dict[str, int] = dict(sensor_pins or DEFAULT_SENSOR_PINS)
        self.config: SensorHardwareConfig = config or SensorHardwareConfig()

        # Przypisujemy każdemu czujnikowi macierz obrotu (można dać inną dla konkretnego palca,
        # jak np. płytka została przylutowana pod innym kątem) i od razu ją sprawdzamy.
        self.mount_rotations: Dict[str, np.ndarray] = {}
        for name in self.sensor_pins:
            raw_mat = (
                mount_rotations[name]
                if (mount_rotations and name in mount_rotations)
                else DEFAULT_MOUNT_ROTATION
            )
            self.mount_rotations[name] = validate_rotation_matrix(raw_mat, name)

        # Tworzymy obiekt kalibratora, który ogarnie liczenie biasu na starcie
        self.calibrator = GyroBiasCalibrator(
            sensor_names=self.sensor_pins.keys(),
            num_samples=self.config.calibration_samples,
        )

        # Zmienne wewnętrzne wypełniane dopiero po wywołaniu open()
        self._gpio_handle: Optional[int] = None
        self._imus: Dict[str, object] = {}
        # Pamięć ostatniego poprawnego odczytu – ratuje nas przed chwilowym błędem I2C na kablu
        self._last_valid: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}

    def open(self) -> None:
        """Otwiera GPIO na Raspberry Pi i budzi po kolei wszystkie 6 czujników."""
        # Importujemy te biblioteki dopiero tutaj, żeby resztę pliku (np. CSVGloveReader)
        # dało się odpalić na zwykłym laptopie bez zainstalowanego lgpio/icm20948.
        import lgpio
        from icm20948 import ICM20948

        self._gpio_handle = lgpio.gpiochip_open(self.config.gpio_chip)

        # Ustawiamy wszystkie piny AD0 na stan wysoki (1), więc wszystkie czujniki
        # siedzą cicho pod adresem 0x69 i nie kłócą się ze sobą na magistrali.
        for pin in self.sensor_pins.values():
            lgpio.gpio_claim_output(self._gpio_handle, pin, 1)

        # Teraz wybudzamy każdy czujnik osobno, wrzucając go na chwilę na adres 0x68
        for name, pin in self.sensor_pins.items():
            lgpio.gpio_write(self._gpio_handle, pin, 0)
            time.sleep(0.01)  # chwila na ustabilizowanie napięcia po przełączeniu
            try:
                imu = ICM20948(i2c_addr=self.config.i2c_addr_active)
                self._configure_imu(imu)
                self._imus[name] = imu
            finally:
                # Nawet jakby wywaliło błąd, zawsze oddajemy pin z powrotem na 1 (adres 0x69),
                # żeby nie zablokować inicjalizacji kolejnych czujników!
                lgpio.gpio_write(self._gpio_handle, pin, 1)

    def _configure_imu(self, imu: object) -> None:
        """Ustawia zakresy pomiarowe i filtr dolnoprzepustowy w danym czujniku."""
        # hasattr zabezpiecza nas na wypadek innej wersji biblioteki icm20948
        if hasattr(imu, "set_gyro_full_scale"):
            imu.set_gyro_full_scale(self.config.gyro_full_scale_dps)
        if hasattr(imu, "set_accelerometer_full_scale"):
            imu.set_accelerometer_full_scale(self.config.accel_full_scale_g)
        if hasattr(imu, "set_gyro_low_pass"):
            imu.set_gyro_low_pass(
                enabled=self.config.dlpf_enabled,
                mode=self.config.gyro_dlpf_mode,
            )
        if hasattr(imu, "set_accelerometer_low_pass"):
            imu.set_accelerometer_low_pass(
                enabled=self.config.dlpf_enabled,
                mode=self.config.accel_dlpf_mode,
            )

    def close(self) -> None:
        """Sprząta po sobie: odkłada wszystkie czujniki na 0x69 i zamyka uchwyt GPIO."""
        if self._gpio_handle is not None:
            import lgpio

            for pin in self.sensor_pins.values():
                try:
                    lgpio.gpio_write(self._gpio_handle, pin, 1)
                except Exception:
                    pass
            lgpio.gpiochip_close(self._gpio_handle)
            self._gpio_handle = None
        self._imus.clear()

    def __enter__(self) -> "GloveSensorReader":
        """Pozwala używać klasy w bloku 'with GloveSensorReader() as reader:'."""
        self.open()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Automatycznie wywołuje close() przy wyjściu z bloku 'with' (nawet po Ctrl+C)."""
        self.close()

    def reset_calibration(self) -> None:
        """Resetuje kalibrację, np. gdybyśmy chcieli ją odpalić jeszcze raz w trakcie pracy."""
        self.calibrator.reset()

    def get_frame(self) -> GloveFrame:
        """
        Zbiera jedną pełną klatkę ze wszystkich 6 czujników i zwraca ją jako GloveFrame.
        Dopóki trwa kalibracja na starcie, ramka ma ustawione is_calibrated=False.
        """
        if self._gpio_handle is None:
            raise RuntimeError("Najpierw otwórz czytnik przez open() albo użyj bloku 'with'.")

        import lgpio

        # Dokładny czas w sekundach z zegara monotonicznego (do liczenia dt w kinematics)
        timestamp = time.perf_counter()
        rotated_gyros: Dict[str, np.ndarray] = {}
        rotated_accs: Dict[str, np.ndarray] = {}

        # Pętla po wszystkich 6 czujnikach
        for name, pin in self.sensor_pins.items():
            imu = self._imus[name]
            # Włączamy konkretny czujnik na adres 0x68
            lgpio.gpio_write(self._gpio_handle, pin, 0)
            try:
                ax, ay, az, gx, gy, gz = imu.read_accelerometer_gyro_data()

                # Zamiana z 'g' i 'deg/s' na jednostki SI ('m/s^2' i 'rad/s')
                acc_si = np.array([ax, ay, az], dtype=np.float64) * G_TO_MS2
                gyro_si = np.array([gx, gy, gz], dtype=np.float64) * DEG_TO_RAD

                # Mnożenie macierzy przez wektor (@) – przerzuca osie z PCB na układ dłoni
                R = self.mount_rotations[name]
                acc_rot = R @ acc_si
                gyro_rot = R @ gyro_si

                # Zapisujemy udany pomiar jako zapas na wypadek błędu w kolejnej klatce
                self._last_valid[name] = (gyro_rot, acc_rot)
            except OSError:
                # Jak na zginanym kablu I2C chwilowo zerwie transmisję, nie wywalamy programu –
                # podstawiamy ostatni dobry wynik (albo bezpieczny wektor grawitacji w górę).
                if name in self._last_valid:
                    gyro_rot, acc_rot = self._last_valid[name]
                else:
                    gyro_rot = np.zeros(3, dtype=np.float64)
                    acc_rot = np.array([G_TO_MS2, 0.0, 0.0], dtype=np.float64)
            finally:
                # Zawsze odłączamy czujnik z adresu 0x68 po odczycie
                lgpio.gpio_write(self._gpio_handle, pin, 1)

            rotated_gyros[name] = gyro_rot
            rotated_accs[name] = acc_rot

        # Wrzucamy bieżące odczyty żyroskopu do kalibratora (po zakończeniu kalibracji nic już nie zmienia)
        is_cal = self.calibrator.update(rotated_gyros)

        # Pakujemy wyniki dla każdego z 6 czujników w obiekty RawSensorData zgodne z kontraktem
        sensors_payload: Dict[str, RawSensorData] = {}
        for name in self.sensor_pins:
            g = rotated_gyros[name]
            a = rotated_accs[name]
            sensors_payload[name] = RawSensorData(
                gyro_raw=Vector3(float(g[0]), float(g[1]), float(g[2])),
                gyro_bias=self.calibrator.get_bias(name),
                acceleration=Vector3(float(a[0]), float(a[1]), float(a[2])),
            )

        return GloveFrame(
            timestamp=timestamp,
            sensors=sensors_payload,
            is_calibrated=is_cal,
        )


class CSVGloveReader:
    """
    Udawana rękawica do testów offline na komputerze bez Raspberry Pi.

    Czyta nagrane wcześniej pliki CSV (w formacie z probki.py), robi dokładnie te same
    przeliczenia jednostek, obroty osi i kalibrację co prawdziwy GloveSensorReader,
    i wypluwa gotowe obiekty GloveFrame. Super opcja, żeby przetestować integrację z Osobą 2.
    """

    # Zamiana numeru kanału z pliku CSV na nazwę czujnika
    CHANNEL_TO_NAME = {
        0: "palm",
        1: "thumb",
        2: "index",
        3: "middle",
        4: "ring",
        5: "pinky",
    }

    def __init__(
        self,
        csv_path: str,
        mount_rotations: Optional[Dict[str, np.ndarray]] = None,
        calibration_samples: int = 75,
    ) -> None:
        self.csv_path = csv_path
        # Takie samo ustawienie i sprawdzenie macierzy rotacji jak w prawdziwym czytniku
        self.mount_rotations = {
            name: validate_rotation_matrix(
                mount_rotations[name]
                if (mount_rotations and name in mount_rotations)
                else DEFAULT_MOUNT_ROTATION,
                name,
            )
            for name in self.CHANNEL_TO_NAME.values()
        }
        self.calibrator = GyroBiasCalibrator(
            sensor_names=self.CHANNEL_TO_NAME.values(),
            num_samples=calibration_samples,
        )

    def stream_frames(self) -> Iterator[GloveFrame]:
        """
        Wczytuje plik CSV i zwraca po jednej ramce GloveFrame (jako generator z yield),
        więc można po tym lecieć zwykłą pętlą 'for frame in reader.stream_frames():'.
        """
        # W CSV jedna klatka (sample_id) jest rozbita na 6 osobnych wierszy (po 1 na czujnik).
        # Ten słownik skleja te 6 wierszy z powrotem w jedną wspólną ramkę.
        grouped: Dict[int, Tuple[float, Dict[str, Tuple[np.ndarray, np.ndarray]]]] = {}

        with open(self.csv_path, "r", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                sid = int(row["sample_id"])
                ts_s = float(row["timestamp_ms"]) / 1000.0  # milisekundy -> sekundy
                name = self.CHANNEL_TO_NAME[int(row["channel"])]

                # Przeliczenie na SI
                acc_si = np.array(
                    [float(row["ax"]), float(row["ay"]), float(row["az"])], dtype=np.float64
                ) * G_TO_MS2
                gyro_si = np.array(
                    [float(row["gx"]), float(row["gy"]), float(row["gz"])], dtype=np.float64
                ) * DEG_TO_RAD

                # Obrót osi przez macierz montażową
                R = self.mount_rotations[name]
                if sid not in grouped:
                    grouped[sid] = (ts_s, {})
                grouped[sid][1][name] = (R @ gyro_si, R @ acc_si)

        # Idziemy po kolei po numerach próbek i oddajemy gotowe ramki GloveFrame
        for sid in sorted(grouped):
            ts_s, sample_map = grouped[sid]
            rot_gyros = {k: v[0] for k, v in sample_map.items()}
            is_cal = self.calibrator.update(rot_gyros)

            sensors_payload = {
                name: RawSensorData(
                    gyro_raw=Vector3(float(g[0]), float(g[1]), float(g[2])),
                    gyro_bias=self.calibrator.get_bias(name),
                    acceleration=Vector3(float(a[0]), float(a[1]), float(a[2])),
                )
                for name, (g, a) in sample_map.items()
            }
            # yield oddaje jedną ramkę i "pauzuje" funkcję do kolejnego obrotu pętli
            yield GloveFrame(timestamp=ts_s, sensors=sensors_payload, is_calibrated=is_cal)
