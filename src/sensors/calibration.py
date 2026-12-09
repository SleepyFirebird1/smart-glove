from typing import Dict, Iterable, List
import numpy as np

from src.models import Vector3


class GyroBiasCalibrator:
    """
    Kalibracja żyroskopu na starcie programu.

    Żyroskop nawet jak leży idealnie płasko na stole, to nigdy nie pokazuje
    czystego zera - zawsze ma jakiś stały błąd (tzw. bias/offset).
    Ta klasa zbiera określoną liczbę nieruchomych próbek ze wszystkich czujników,
    liczy z nich średnią i zapamiętuje ten błąd, żeby później dało się go odjąć.
    """

    def __init__(
        self,
        sensor_names: Iterable[str],
        num_samples: int = 100,
        max_motion_rad_s: float = 0.35,
    ) -> None:
        # Zamieniamy nazwy czujników ('palm', 'thumb' itd.) na zwykłą listę
        self.sensor_names: List[str] = list(sensor_names)
        # Ile dobrych, nieruchomych klatek musimy zebrać (np. 100)
        self.num_samples: int = num_samples
        # Próg ruchu w rad/s (0.35 rad/s to ok. 20 stopni/s).
        # Jak ktoś w trakcie kalibracji drgnie ręką albo szturchnie stół,
        # to odrzucamy taką próbkę, żeby nie zepsuła średniej.
        self.max_motion_rad_s: float = max_motion_rad_s

        # Ustawiamy wszystkie zmienne startowe na zero
        self.reset()

    def reset(self) -> None:
        """Czyści zebrane dotychczas dane – przydaje się przy starcie albo rekalibracji."""
        # Słownik z pustymi listami na próbki, osobno dla każdego czujnika
        self._samples: Dict[str, List[np.ndarray]] = {n: [] for n in self.sensor_names}
        # Na start zakładamy zerowy błąd, dopóki nie policzymy prawdziwego
        self._biases: Dict[str, Vector3] = {
            n: Vector3(0.0, 0.0, 0.0) for n in self.sensor_names
        }
        # Flaga dla reszty programu: False = trwa kalibracja, nie ruszać kursorem!
        self.is_calibrated: bool = False
        # Licznik odrzuconych ramek (jakbyśmy chcieli podejrzeć, ile razy ręka drgnęła)
        self.rejected_frames: int = 0

    @property
    def progress(self) -> float:
        """Zwraca postęp kalibracji jako ułamek od 0.0 (0%) do 1.0 (100%)."""
        if not self.sensor_names:
            return 1.0
        # Sprawdzamy, ile próbek wpadło już dla pierwszego czujnika (wszystkie zbierają po równo)
        collected = len(self._samples[self.sensor_names[0]])
        # min(1.0, ...) pilnuje, żeby wynik nigdy nie wyszedł powyżej 100%
        return min(1.0, collected / self.num_samples)

    def update(self, rotated_gyros: Dict[str, np.ndarray]) -> bool:
        """
        Wrzuca jedną nową ramkę odczytów żyroskopu (w rad/s, już po obróceniu osi).
        Zwraca True, kiedy kalibracja się zakończy i bias jest gotowy.
        """
        # Jeśli już się skalibrowaliśmy, to nic więcej tu nie liczymy
        if self.is_calibrated:
            return True

        # Zabezpieczenie: gdyby w tej klatce brakowało danych z któregoś czujnika, pomijamy ją
        if any(name not in rotated_gyros for name in self.sensor_names):
            return False

        # Sprawdzamy każdy czujnik, czy rękawica akurat nie była w ruchu
        for name in self.sensor_names:
            # np.linalg.norm liczy długość wektora [gx, gy, gz], czyli całkowitą prędkość obrotu
            if float(np.linalg.norm(rotated_gyros[name])) > self.max_motion_rad_s:
                self.rejected_frames += 1
                # Wykryto ruch – przerywamy i nie zapisujemy tej klatki
                return False

        # Skoro dotarliśmy tutaj, to wszystkie 6 czujników stało w miejscu – dopisujemy próbki
        for name in self.sensor_names:
            self._samples[name].append(rotated_gyros[name])

        # Sprawdzamy, czy mamy już komplet (np. 100 próbek)
        if len(self._samples[self.sensor_names[0]]) >= self.num_samples:
            for name in self.sensor_names:
                # np.vstack skleja listę 100 wektorów w jedną macierz 100x3,
                # a np.mean(..., axis=0) liczy średnią osobno dla kolumny X, Y i Z
                mean_vec = np.mean(np.vstack(self._samples[name]), axis=0)
                # Zapisujemy wynik jako nasz kontraktowy Vector3 (rzutując na zwykłe floaty)
                self._biases[name] = Vector3(
                    float(mean_vec[0]),
                    float(mean_vec[1]),
                    float(mean_vec[2]),
                )
            # Gotowe! Od tej pory get_frame() będzie wysyłać is_calibrated = True
            self.is_calibrated = True

        return self.is_calibrated

    def get_bias(self, sensor_name: str) -> Vector3:
        """Zwraca wyliczony błąd (offset) dla wybranego czujnika, np. 'palm'."""
        return self._biases[sensor_name]
