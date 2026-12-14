from dataclasses import dataclass
from enum import Enum
import os
import struct
import time

try:
    from src.models import ActionCommand, GestureType
except ImportError:
    # Zastepcze definicje kontraktu do czasu uzupelnienia pliku src/models.py
    class GestureType(Enum):
        NONE = "none"
        LEFT_CLICK = "left_click"
        RIGHT_CLICK = "right_click"
        DOUBLE_CLICK = "double_click"
        DRAG_START = "drag_start"
        DRAG_END = "drag_end"
        SCROLL_UP = "scroll_up"
        SCROLL_DOWN = "scroll_down"

    @dataclass
    class ActionCommand:
        dx: int
        dy: int
        gesture: GestureType


class HIDController:
    def __init__(self, devicePath: str = "/dev/hidg0", dryRun: bool = False, scrollStep: int = 3):
        self.devicePath = devicePath
        self.dryRun = dryRun
        self.scrollStep = scrollStep
        self.clickDelay = 0.02
        self.doubleClickDelay = 0.08
        self.isDragging = False
        self.hidFile = None
        if not self.dryRun:
            if os.path.exists(self.devicePath):
                # Otwarcie urzadzenia bez buforowania dla natychmiastowego wysylania raportow HID
                self.hidFile = open(self.devicePath, "wb", buffering=0)
            else:
                print(f"[HID] Brak urzadzenia {self.devicePath}, przejscie w tryb testowy")
                self.dryRun = True

    def clampByte(self, value: int) -> int:
        if value > 127:
            return 127
        if value < -127:
            return -127
        return value

    def sendReport(self, buttons: int, dx: int, dy: int, wheel: int) -> None:
        # Format 4-bajtowego raportu USB HID
        report = struct.pack(
            "Bbbb",
            buttons,
            self.clampByte(dx),
            self.clampByte(dy),
            self.clampByte(wheel),
        )
        if self.dryRun:
            print(f"[HID TEST] buttons={buttons} dx={dx} dy={dy} wheel={wheel} bytes={report.hex()}")
            return
        if self.hidFile is None:
            self.hidFile = open(self.devicePath, "wb", buffering=0)
        self.hidFile.write(report)

    def sendMove(self, dx: int, dy: int) -> None:
        remX = int(dx)
        remY = int(dy)
        buttons = 1 if self.isDragging else 0
        # Podzial wiekszego przesuniecia na kroki
        while remX != 0 or remY != 0:
            stepX = self.clampByte(remX)
            stepY = self.clampByte(remY)
            self.sendReport(buttons, stepX, stepY, 0)
            remX -= stepX
            remY -= stepY

    def sendClick(self, buttonMask: int) -> None:
        self.sendReport(buttonMask, 0, 0, 0)
        time.sleep(self.clickDelay)
        self.sendReport(0, 0, 0, 0)

    def ExecuteAction(self, command: ActionCommand) -> None:
        if command.dx != 0 or command.dy != 0:
            self.sendMove(command.dx, command.dy)

        if command.gesture == GestureType.NONE:
            return
        elif command.gesture == GestureType.LEFT_CLICK:
            self.isDragging = False
            self.sendClick(1)
        elif command.gesture == GestureType.RIGHT_CLICK:
            self.isDragging = False
            self.sendClick(2)
        elif command.gesture == GestureType.DOUBLE_CLICK:
            self.isDragging = False
            self.sendClick(1)
            time.sleep(self.doubleClickDelay)
            self.sendClick(1)
        elif command.gesture == GestureType.DRAG_START:
            self.isDragging = True
            self.sendReport(1, 0, 0, 0)
        elif command.gesture == GestureType.DRAG_END:
            self.isDragging = False
            self.sendReport(0, 0, 0, 0)
        elif command.gesture == GestureType.SCROLL_UP:
            self.sendReport(1 if self.isDragging else 0, 0, 0, self.scrollStep)
        elif command.gesture == GestureType.SCROLL_DOWN:
            self.sendReport(1 if self.isDragging else 0, 0, 0, -self.scrollStep)

    def Reset(self) -> None:
        self.isDragging = False
        self.sendReport(0, 0, 0, 0)

    def Close(self) -> None:
        if self.dryRun:
            self.Reset()
            return
        if self.hidFile is not None:
            self.Reset()
            self.hidFile.close()
            self.hidFile = None

    execute_action = ExecuteAction
    close = Close
