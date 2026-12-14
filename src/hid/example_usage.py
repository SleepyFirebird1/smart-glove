import os
import sys
import time

# Dodanie katalogu glownego repozytorium do sys.path przy bezposrednim uruchomieniu pliku
projectRoot = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if projectRoot not in sys.path:
    sys.path.insert(0, projectRoot)

from src.hid.pc_socket import PCSocketController
from src.hid.usb_gadget import ActionCommand, GestureType, HIDController


def buildTestCommands() -> list:
    commands = []
    commands.append(ActionCommand(dx=25, dy=-10, gesture=GestureType.NONE))
    commands.append(ActionCommand(dx=200, dy=-150, gesture=GestureType.NONE))
    commands.append(ActionCommand(dx=0, dy=0, gesture=GestureType.LEFT_CLICK))
    commands.append(ActionCommand(dx=0, dy=0, gesture=GestureType.RIGHT_CLICK))
    commands.append(ActionCommand(dx=0, dy=0, gesture=GestureType.DOUBLE_CLICK))
    commands.append(ActionCommand(dx=0, dy=0, gesture=GestureType.DRAG_START))
    commands.append(ActionCommand(dx=40, dy=15, gesture=GestureType.NONE))
    commands.append(ActionCommand(dx=0, dy=0, gesture=GestureType.DRAG_END))
    commands.append(ActionCommand(dx=0, dy=0, gesture=GestureType.SCROLL_UP))
    commands.append(ActionCommand(dx=0, dy=0, gesture=GestureType.SCROLL_DOWN))
    return commands


def RunExample(useSocket: bool = True, targetIp: str = "127.0.0.1", port: int = 5005, dryRun: bool = True) -> None:
    if useSocket:
        controller = PCSocketController(targetIp=targetIp, port=port, dryRun=dryRun)
    else:
        controller = HIDController(dryRun=dryRun)
    try:
        for command in buildTestCommands():
            print(f"Komenda: dx={command.dx}, dy={command.dy}, gesture={command.gesture.value}")
            controller.ExecuteAction(command)
            time.sleep(0.1)
    finally:
        controller.Close()


if __name__ == "__main__":
    RunExample()
