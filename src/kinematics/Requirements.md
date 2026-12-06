# Wymagania teoretyczne dla komponentu `kinematics`

## 1. Kontrakt danych wejściowych (6x IMU – 6-DOF)

Moduł `kinematics` odbiera surowe, skalibrowane fizycznie wektory z 6 czujników 6-DOF (śródręcze `palm` oraz 5 palców: `thumb`, `index`, `middle`, `ring`, `pinky`) w pojedynczej ramce `GloveFrame`. Fuzja czujników (6-osiowy filtr Madgwicka/Mahony’ego) oraz wyliczanie kwaternionów orientacji realizowane są wewnętrznie w module `kinematics`.

* **`timestamp`** (`float`, jednostka: `s`) – znacznik czasu z zegara monotonicznego (`time.perf_counter()`), służący do wyliczenia dokładnego kroku czasowego $\Delta t = t_n - t_{n-1}$ na potrzeby całkowania żyroskopu, fuzji czujników oraz filtrów wygładzających.
* **`gyro_raw`** (`Vector3`, jednostka: `rad/s`) – surowa prędkość kątowa żyroskopu (po przeliczeniu z rejestrów LSB na radiany na sekundę, przed odjęciem biasu).
* **`gyro_bias`** (`Vector3`, jednostka: `rad/s`) – stały offset spoczynkowy żyroskopu wyznaczony podczas kalibracji startowej.
* **`acceleration`** (`Vector3`, jednostka: `m/s²`) – skalibrowane przyspieszenie liniowe (wektor grawitacji + przyspieszenie ruchu), stanowiące drugie wejście dla 6-osiowego filtru fuzji oraz detekcji bezruchu (ZUPT).
* **`is_calibrated`** (`bool`) – flaga informująca, czy warstwa sprzętowa zakończyła wstępny pomiar `gyro_bias`.

---

## 2. Układ współrzędnych i weryfikacja osi

### Pozycja bazowa i definicja kierunków
Pozycja bazowa (zerowa): **dłoń ułożona płasko, wnętrzem skierowanym w dół.**

* **Oś X (pionowa – góra / dół):** przebija dłoń prostopadle od grzbietu w stronę wnętrza. Dodatnia (`+`) w górę.
* **Oś Y (poprzeczna – kciuk / mały palec):** przebija dłoń poziomo w poprzek.
* **Oś Z (wzdłużna – przód / tył):** przebija dłoń poziomo wzdłuż palców, od nadgarstka w stronę końca palców. Dodatnia (`+`) do przodu.

> **Ważne:** Ta sama definicja kierunków osi lokalnych (`X`, `Y`, `Z`) obowiązuje dla **każdego z 6 czujników** w pozycji bazowej (dla palców odniesieniem jest wzdłużna oś danego palca oraz jego powierzchnia grzbietowa/paznokciowa).

### Dwa przypadki montażowe (Reguła prawej dłoni)
Wszystkie standardowe biblioteki fuzji (Madgwick, Mahony, `scipy.spatial.transform.Rotation`) wymagają **prawoskrętnego układu współrzędnych (Right-Handed Coordinate System)**. Gdy oś **X** wskazuje **w górę**, a oś **Z** **do przodu**, z iloczynu wektorowego ($\vec{Y} = \vec{Z} \times \vec{X}$) oś **Y** musi wskazywać **w lewo**:

* **Przypadek A: Rękawica na PRAWEJ dłoni**
  * Oś **X (`+`)**: w górę (od grzbietu dłoni).
  * Oś **Z (`+`)**: do przodu (w stronę palców).
  * Oś **Y (`+`)**: **w lewo, czyli w stronę kciuka** (od małego palca do kciuka).
  * *Weryfikacja obrotu (reguła prawej dłoni):*
    * Obrót dłoni w poziomie **w prawo** (zgodnie ze wskazówkami zegara patrząc z góry) generuje **ujemne `gyro.x`** $\rightarrow$ wymaga mnożnika `invert_x = -1`, aby kursor poruszał się w prawo (`+dx`).
    * Podniesienie palców **w górę** (obrót wokół osi Y) generuje **ujemne `gyro.y`** $\rightarrow$ znak mnożnika `invert_y` dobierany jest tak, aby ruch w górę dawał ruch kursora w górę zgodnie z konwencją osi Y w warstwie HID.

* **Przypadek B: Rękawica na LEWEJ dłoni**
  * Oś **X (`+`)**: w górę (od grzbietu dłoni).
  * Oś **Z (`+`)**: do przodu (w stronę palców).
  * Oś **Y (`+`)**: **w lewo, czyli w stronę małego palca** (od kciuka do małego palca).
  * *Weryfikacja obrotu:*
    * Zachowanie prawoskrętności układu jest warunkiem poprawnego liczenia kwaternionu. Zmiana dłoni (prawa $\leftrightarrow$ lewa) nie zmienia znaków obrotów w przestrzeni pokoju dla ruchu kursora, lecz zmienia stronę dłoni (kciuk vs mały palec), co ma znaczenie przy mapowaniu cech palców w module gestów (odwrotny znak przywodzenia/odwodzenia kciuka).

### Wyjątek anatomiczny – kciuk (`thumb`)
* Czujnik na kciuku jest wyrównywany sprzętowo do **lokalnego układu kciuka** (oś `Z` wzdłuż paliczka ku końcowi kciuka, oś `X` prostopadle od grzbietu/paznokcia kciuka, oś `Y` zgodnie z regułą prawej dłoni).
* Naturalne skręcenie i odchylenie anatomiczne kciuka względem śródręcza (ok. `45°–60°`) nie jest korygowane sprzętowo — usuwa je **kalibracja anatomiczna (`Zero-Pose`)** wykonywana w module `kinematics`.

### Procedura weryfikacji sprzętowej (przed pierwszym uruchomieniem)
1. Sprawdzić nadruk osi `X, Y, Z` na płytce PCB każdego czujnika.
2. Jeśli fizyczne osie płytki nie pokrywają się z powyższą definicją, warstwa `sensor_reader` nakłada stałą **macierz rotacji montażowej** przed wysłaniem ramki `GloveFrame`.
3. Wykonać testy ruchowe na żywo i sprawdzić znaki odczytów:
   * Przechylenie dłoni palcami w dół $\rightarrow$ kontrola znaku `gyro.y` oraz składowej grawitacji na `acceleration.z`.
   * Obrót dłoni w prawo w poziomie $\rightarrow$ kontrola znaku `gyro.x`.
   * Przechylenie dłoni na bok (na mały palec) $\rightarrow$ kontrola znaku `gyro.z` oraz składowej grawitacji na `acceleration.y`.

---

## 3. Procedura kalibracji (Szum żyroskopu + Geometria dłoni)

Kalibracja realizowana jest jako **jeden zintegrowany proces startowy (ok. `2.0 s`)** bezpośrednio po uruchomieniu programu, gdy użytkownik trzyma otwartą, płaską dłoń nieruchomo w pozycji bazowej:

1. **Etap I – Kalibracja statyczna biasu żyroskopu (`0.0 s – 1.5 s`, warstwa `sensor_reader`):**
   * Zbierane jest pierwsze `N` próbek w bezruchu (np. `150` próbek przy `100 Hz`); w trakcie tego etapu wysyłana jest flaga `is_calibrated = False`, co blokuje ruch kursora oraz wyjście gestów.
   * Dla każdej osi wyliczany jest średni offset szumu spoczynkowego:
     $$\text{gyro\_bias} = \frac{1}{N} \sum_{i=1}^{N} \text{gyro\_raw}_i$$
   * Po zakończeniu zbierania próbek `is_calibrated` przechodzi na `True`, a wyznaczony wektor `gyro_bias` przekazywany jest w każdej ramce.

2. **Etap II – Kalibracja anatomiczna `Zero-Pose` (`1.5 s – 2.0 s`, moduł `kinematics`):**
   * Po otrzymaniu `is_calibrated = True` filtr fuzji stabilizuje kwaterniony wszystkich 6 czujników w pozycji otwartej dłoni.
   * Moduł zapisuje relatywne kwaterniony bazowe $q_{\text{offset}, i}$ każdego palca względem śródręcza (`palm`), dzięki czemu kompensuje zarówno naturalne skręcenie kciuka, jak i różnice w ułożeniu czujników na tkaninie.

3. **Korekcja ciągła w locie (ZUPT – *Zero Velocity Update*):**
   * Podczas pracy moduł `kinematics` monitoruje wariancję `gyro_clean` (`gyro_raw - active_bias`) oraz `acceleration`.
   * W chwilach bezruchu dłoni lub aktywnego gestu sprzęgła (`CLUTCH`) lokalny bias jest płynnie korygowany filtrem wykładniczym (EMA), co ogranicza dryf temperaturowy i dryf w osi pionowej (Yaw).

---

## 4. Struktury danych (`models.py` / kontrakty wewnętrzne)

### A. Kontrakt wejściowy (odbierany z `sensor_reader.py`)

```python
from dataclasses import dataclass
from typing import Dict

@dataclass(frozen=True)
class Vector3:
    x: float
    y: float
    z: float

@dataclass(frozen=True)
class RawSensorData:
    gyro_raw: Vector3                   # Surowa prędkość kątowa [rad/s]
    gyro_bias: Vector3                  # Offset spoczynkowy wyznaczony przy starcie [rad/s]
    acceleration: Vector3               # Skalibrowane przyspieszenie liniowe [m/s^2]

@dataclass(frozen=True)
class GloveFrame:
    timestamp: float                    # time.perf_counter() [s]
    sensors: Dict[str, RawSensorData]   # Klucze: 'palm', 'thumb', 'index', 'middle', 'ring', 'pinky'
    is_calibrated: bool = True          # False podczas zbierania próbek kalibracyjnych