import json
import os
import socket
import sys

# Dodanie katalogu glownego repozytorium do sys.path przy bezposrednim uruchomieniu pliku
projectRoot = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if projectRoot not in sys.path:
    sys.path.insert(0, projectRoot)

from src.hid.usb_gadget import ActionCommand, GestureType


class PCSocketController:
    def __init__(self, targetIp: str = "127.0.0.1", port: int = 5005, dryRun: bool = False):
        self.targetIp = targetIp
        self.port = port
        self.dryRun = dryRun
        self.udpSocket = None
        if not self.dryRun:
            self.udpSocket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def sendPacket(self, dx: int, dy: int, gestureValue: str) -> None:
        payload = json.dumps({
            "dx": dx,
            "dy": dy,
            "gesture": gestureValue,
        }).encode("utf-8")
        if self.dryRun:
            print(f"[UDP TEST] -> {self.targetIp}:{self.port} {payload.decode('utf-8')}")
            return
        if self.udpSocket is None:
            self.udpSocket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udpSocket.sendto(payload, (self.targetIp, self.port))

    def ExecuteAction(self, command: ActionCommand) -> None:
        self.sendPacket(int(command.dx), int(command.dy), command.gesture.value)

    def Reset(self) -> None:
        self.sendPacket(0, 0, "reset")

    def Close(self) -> None:
        if self.dryRun:
            self.Reset()
            return
        if self.udpSocket is not None:
            self.Reset()
            self.udpSocket.close()
            self.udpSocket = None

    execute_action = ExecuteAction
    close = Close


class PCSocketServer:
    def __init__(self, bindIp: str = "0.0.0.0", port: int = 5005, scrollStep: int = 3, dryRun: bool = False):
        self.bindIp = bindIp
        self.port = port
        self.scrollStep = scrollStep
        self.dryRun = dryRun
        self.isDragging = False
        self.running = False
        self.udpSocket = None
        self.mouse = None
        self.leftButton = None
        self.rightButton = None
        if not self.dryRun:
            # Leniwy import pynput pozwala uruchamiac klienta na RPi bez srodowiska graficznego
            from pynput.mouse import Button, Controller
            self.mouse = Controller()
            self.leftButton = Button.left
            self.rightButton = Button.right

    def releaseDrag(self) -> None:
        if self.isDragging:
            if not self.dryRun:
                self.mouse.release(self.leftButton)
            self.isDragging = False

    def applyAction(self, dx: int, dy: int, gesture: str) -> None:
        if self.dryRun:
            print(f"[PC SERVER TEST] dx={dx} dy={dy} gesture={gesture}")
            if gesture == GestureType.DRAG_START.value:
                self.isDragging = True
            elif gesture in (
                GestureType.DRAG_END.value,
                GestureType.LEFT_CLICK.value,
                GestureType.RIGHT_CLICK.value,
                GestureType.DOUBLE_CLICK.value,
                "reset",
            ):
                self.isDragging = False
            return

        if dx != 0 or dy != 0:
            self.mouse.move(dx, dy)

        if gesture == GestureType.NONE.value:
            return
        elif gesture == GestureType.LEFT_CLICK.value:
            self.releaseDrag()
            self.mouse.click(self.leftButton, 1)
        elif gesture == GestureType.RIGHT_CLICK.value:
            self.releaseDrag()
            self.mouse.click(self.rightButton, 1)
        elif gesture == GestureType.DOUBLE_CLICK.value:
            self.releaseDrag()
            self.mouse.click(self.leftButton, 2)
        elif gesture == GestureType.DRAG_START.value:
            if not self.isDragging:
                self.mouse.press(self.leftButton)
                self.isDragging = True
        elif gesture == GestureType.DRAG_END.value:
            self.releaseDrag()
        elif gesture == GestureType.SCROLL_UP.value:
            self.mouse.scroll(0, self.scrollStep)
        elif gesture == GestureType.SCROLL_DOWN.value:
            self.mouse.scroll(0, -self.scrollStep)
        elif gesture == "reset":
            self.releaseDrag()

    def HandlePacket(self, rawData: bytes) -> None:
        try:
            packet = json.loads(rawData.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return
        if not isinstance(packet, dict):
            return
        dx = int(packet.get("dx", 0))
        dy = int(packet.get("dy", 0))
        gesture = str(packet.get("gesture", GestureType.NONE.value))
        self.applyAction(dx, dy, gesture)

    def Start(self) -> None:
        self.udpSocket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udpSocket.bind((self.bindIp, self.port))
        # Krotki timeout umozliwia poprawne przerwanie petli przez Ctrl+C
        self.udpSocket.settimeout(0.5)
        self.running = True
        print(f"[PC SERVER] Nasluch UDP na {self.bindIp}:{self.port}")
        try:
            while self.running:
                try:
                    rawData, _ = self.udpSocket.recvfrom(1024)
                except socket.timeout:
                    continue
                self.HandlePacket(rawData)
        except KeyboardInterrupt:
            print("[PC SERVER] Zatrzymywanie serwera")
        finally:
            self.Stop()

    def Stop(self) -> None:
        self.running = False
        self.releaseDrag()
        if self.udpSocket is not None:
            self.udpSocket.close()
            self.udpSocket = None

    close = Stop


def RunServer(bindIp: str = "0.0.0.0", port: int = 5005) -> None:
    server = PCSocketServer(bindIp=bindIp, port=port)
    server.Start()


if __name__ == "__main__":
    RunServer()
