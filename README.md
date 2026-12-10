# 🧤 Smart Glove

An intelligent wearable glove powered by Raspberry Pi and 6 IMU sensors for wireless/wired mouse control and basic gesture recognition on Linux systems.

---

## 📖 Overview

**Smart Glove** translates hand orientation and finger flexion into real-time system events (cursor movement, clicks, scrolling, and keyboard shortcuts). Using a Raspberry Pi configured as a USB HID Gadget (or optionally over a local network socket), the glove acts as a plug-and-play pointing device for Linux without requiring external drivers on the host machine.

---

## ✨ Key Features

* **6-IMU Sensor Fusion:** Reads raw accelerometer, gyroscope, and magnetometer data via I2C/SPI and applies Madgwick/Complementary filtering for drift-free orientation tracking.
* **Smooth Cursor Control:** Converts hand pitch/yaw into relative cursor movement ($\Delta X, \Delta Y$) with configurable sensitivity and deadzones.
* **Gesture Recognition:** Detects finger bends to trigger left/right clicks, scrolling, and basic static/dynamic gestures.
* **Plug & Play USB HID:** Emulates a standard mouse and keyboard directly through the Linux USB Gadget API (`/dev/hidg0`), with an optional UDP/WebSocket fallback for PC testing.
* **Hardware-Free Simulator:** Built-in mock data generator (`GloveFrame`) allowing developers to test kinematics and HID pipelines without physical hardware.

---

## 📂 Project Structure

```text
smart-glove/
├── .gitignore              # Ignores __pycache__, .venv, IDE files, logs
├── requirements.txt        # Shared dependencies (numpy, smbus2, ahrs, pynput, pytest)
├── config.yaml             # Settings: mouse sensitivity, I2C addresses, flex thresholds
├── main.py                 # Entry point connecting all modules (Bogdan)
│
├── src/
│   ├── __init__.py
│   ├── models.py           # DATA CONTRACTS (GloveFrame, ActionCommand) - Do not break!
│   │
│   ├── sensors/            # Hardware & Filtering Module (Adam)
│   │   ├── __init__.py
│   │   ├── reader.py       # I2C/SPI reading from 6 IMUs + filtering (Madgwick/Complementary)
│   │   └── calibration.py  # Gyroscope and magnetometer calibration script
│   │
│   ├── kinematics/         # Math & Gesture Module (Bartek)
│   │   ├── __init__.py
│   │   ├── cursor.py       # Hand orientation to (dx, dy) translation + deadzone
│   │   └── gestures.py     # Click, scroll, and gesture detection
│   │
│   ├── hid/                # System Output Module (Marcin)
│   │   ├── __init__.py
│   │   ├── usb_gadget.py   # Writes HID reports to /dev/hidg0 on Raspberry Pi
│   │   └── pc_socket.py    # Optional: Network client (UDP/WebSocket) for PC
│   │
│   └── simulator/          # Testing & Mock Module (Bogdan)
│       ├── __init__.py
│       └── mock_glove.py   # Synthetic GloveFrame generator for hardware-free testing
│
└── tests/                  # Unit and integration tests (pytest)
    ├── test_kinematics.py
    └── test_pipeline.py
```

---

## 👥 Team & Responsibilities

| Member | Module(s) | Responsibilities |
| :--- | :--- | :--- |
| **Adam** | `src/sensors/` | Raspberry Pi hardware communication, reading raw data from 6 IMUs, noise filtering (Madgwick filter), and sensor calibration. |
| **Bartek** | `src/kinematics/` | Translating 6-IMU orientations into relative cursor movement ($\Delta X, \Delta Y$), finger flex state detection, and static/dynamic gestures. |
| **Marcin** | `src/hid/` | Translating logic into OS events — mouse and shortcut emulation on the target Linux machine via USB HID Gadget or network socket. |
| **Bogdan** | `main.py`, `src/simulator/` | System integration, main loop execution, configuration management (`config.yaml`), and building the synthetic data simulator for team testing. |

---

## 🚀 Getting Started

### 1. Prerequisites
* Raspberry Pi (Zero W / 4 / 5) with USB OTG support enabled (for `/dev/hidg0`), or any Linux PC for simulation mode.
* Python 3.9+
* I2C enabled (`sudo raspi-config` -> Interface Options -> I2C).

### 2. Installation
```bash
git clone https://github.com/<your-username>/smart-glove.git
cd smart-glove

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Configuration
Adjust sensor I2C addresses, deadzones, cursor sensitivity, and gesture thresholds in `config.yaml` before running.

### 4. Running the Application
* **Hardware Mode (on Raspberry Pi):**
  ```bash
  python main.py
  ```
* **Simulation Mode (without physical glove):**
  ```bash
  python main.py --simulate
  ```

### 5. Running Tests
```bash
pytest tests/
```

---

## 🔀 Git Workflow & Contribution Rules

To keep collaboration clean and avoid merge conflicts, we follow a lightweight branching model:

### Branches
* **`main`** — Production-ready, 100% tested code (used for demos and final submission). Direct pushes are blocked (`git push origin main` is forbidden).
* **`dev`** — Main integration branch where daily work is merged.
* **`feature/<module>-<description>`** — Short-lived working branches created from `dev`.
  * *Examples:*
    * `feature/sensors-i2c-mux` *(Adam)*
    * `feature/kinematics-click-detection` *(Bartek)*
    * `feature/hid-usb-descriptor` *(Marcin)*
    * `feature/sim-sine-wave` *(Bogdan)*

### Golden Commit Rule
> **If you have to use the word `"and"` when thinking of a commit message, the commit is too big.** Split it into two smaller, atomic commits!

* ✅ *Good:* `feat(kinematics): add deadzone filtering for cursor movement`
* ❌ *Bad:* `feat(kinematics): add deadzone filtering and implement right click gesture`

### Data Contracts (`src/models.py`)
`GloveFrame` and `ActionCommand` in `src/models.py` serve as the strict interface between modules. Any changes to these data structures must be agreed upon by the whole team first.