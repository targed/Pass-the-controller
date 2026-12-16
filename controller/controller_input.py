# AI Disclaimer: AI was used to help write the code, but we have
# confirmed the reasoning in it and verified the outcome. This is
# listed as a Capstone Rule.
from __future__ import annotations

import argparse
import ctypes
import os
import socket
import struct
import time
from dataclasses import dataclass
from typing import Optional

# Packet Structure
#   seq     : uint16  (0..65535 monotonic packet counter)
#   buttons : uint16  (16-bit bitmask of standard gamepad buttons)
#   lx, ly  : int16   (left stick X/Y, -32768..32767, +Y = up)
#   rx, ry  : int16   (right stick X/Y, -32768..32767, +Y = up)
#   lt, rt  : uint8   (left/right triggers, 0..255)
PACKET_FMT = "!HHhhhhBB"
PACKET_SIZE = struct.calcsize(PACKET_FMT)  # 14 bytes

# Button bitmasks
BTN_DPAD_UP = 0x0001
BTN_DPAD_DOWN = 0x0002
BTN_DPAD_LEFT = 0x0004
BTN_DPAD_RIGHT = 0x0008
BTN_START = 0x0010
BTN_BACK = 0x0020
BTN_LEFT_THUMB = 0x0040
BTN_RIGHT_THUMB = 0x0080
BTN_LEFT_SHOULDER = 0x0100
BTN_RIGHT_SHOULDER = 0x0200
BTN_GUIDE = 0x0400
BTN_A = 0x1000
BTN_B = 0x2000
BTN_X = 0x4000
BTN_Y = 0x8000

BUTTON_NAMES = {
    BTN_DPAD_UP: "D-Pad Up",
    BTN_DPAD_DOWN: "D-Pad Down",
    BTN_DPAD_LEFT: "D-Pad Left",
    BTN_DPAD_RIGHT: "D-Pad Right",
    BTN_START: "Start",
    BTN_BACK: "Back",
    BTN_LEFT_THUMB: "L3",
    BTN_RIGHT_THUMB: "R3",
    BTN_LEFT_SHOULDER: "LB",
    BTN_RIGHT_SHOULDER: "RB",
    BTN_GUIDE: "Guide",
    BTN_A: "A",
    BTN_B: "B",
    BTN_X: "X",
    BTN_Y: "Y",
}

# Host override: hold LB + RB + Down + A to reclaim control
HOST_OVERRIDE_INPUT = BTN_LEFT_SHOULDER | BTN_RIGHT_SHOULDER | BTN_DPAD_DOWN | BTN_A


@dataclass(frozen=True)
class ControllerState:
    seq: int = 0
    buttons: int = 0
    lx: int = 0
    ly: int = 0
    rx: int = 0
    ry: int = 0
    lt: int = 0
    rt: int = 0

    def pack(self) -> bytes:
        return struct.pack(
            PACKET_FMT,
            self.seq & 0xFFFF,
            self.buttons & 0xFFFF,
            max(-32768, min(32767, self.lx)),
            max(-32768, min(32767, self.ly)),
            max(-32768, min(32767, self.rx)),
            max(-32768, min(32767, self.ry)),
            max(0, min(255, self.lt)),
            max(0, min(255, self.rt)),
        )

    @classmethod
    def unpack(cls, raw: bytes) -> "ControllerState":
        if (len(raw) != PACKET_SIZE):
            raise ValueError(f"Expected {PACKET_SIZE}-byte packet, got {len(raw)}")
        return cls(*struct.unpack(PACKET_FMT, raw))


def is_newer_seq(seq: int, last_seq: int) -> bool:
    """Return True if `seq` is newer than `last_seq` with uint16 wraparound."""
    if (last_seq < 0):
        return True
    diff = (seq - last_seq) & 0xFFFF
    return 0 < diff < 32768


# Physical Controller Reader
"""
Reads controller input and normalizes it so that it outputs correctly.
"""
class PhysicalControllerReader:
    def __init__(
        self,
        device_index: int = 0,
        deadzone: int = 2400,
        mappings_file: Optional[str] = None,
        positional_buttons: bool = False,
    ):
        if positional_buttons:
            os.environ["SDL_GAMECONTROLLER_USE_BUTTON_LABELS"] = "0"

        # Note: This is imported here instead of the beginning so that Switch
        # controller mappings can be configured correctly, since their buttons
        # differ from other controllers.
        import sdl2

        self.sdl2 = sdl2
        self.device_index = device_index
        self.deadzone = deadzone
        self.seq = 0
        self.controller = None
        self.raw_joystick = None

        if (sdl2.SDL_Init(sdl2.SDL_INIT_GAMECONTROLLER | sdl2.SDL_INIT_JOYSTICK) != 0):
            err = sdl2.SDL_GetError().decode("utf-8", errors="replace")
            raise RuntimeError(f"SDL_Init failed: {err}")

        if (mappings_file):
            added = sdl2.SDL_GameControllerAddMappingsFromFile(mappings_file.encode("utf-8"))
            if added < 0:
                err = sdl2.SDL_GetError().decode("utf-8", errors="replace")
                print(f"[capture] Warning: could not load '{mappings_file}': {err}")
            else:
                print(f"[capture] Loaded {added} controller mappings from '{mappings_file}'.")

        self._sdl_button_map = [
            (sdl2.SDL_CONTROLLER_BUTTON_DPAD_UP, BTN_DPAD_UP),
            (sdl2.SDL_CONTROLLER_BUTTON_DPAD_DOWN, BTN_DPAD_DOWN),
            (sdl2.SDL_CONTROLLER_BUTTON_DPAD_LEFT, BTN_DPAD_LEFT),
            (sdl2.SDL_CONTROLLER_BUTTON_DPAD_RIGHT, BTN_DPAD_RIGHT),
            (sdl2.SDL_CONTROLLER_BUTTON_START, BTN_START),
            (sdl2.SDL_CONTROLLER_BUTTON_BACK, BTN_BACK),
            (sdl2.SDL_CONTROLLER_BUTTON_LEFTSTICK, BTN_LEFT_THUMB),
            (sdl2.SDL_CONTROLLER_BUTTON_RIGHTSTICK, BTN_RIGHT_THUMB),
            (sdl2.SDL_CONTROLLER_BUTTON_LEFTSHOULDER, BTN_LEFT_SHOULDER),
            (sdl2.SDL_CONTROLLER_BUTTON_RIGHTSHOULDER, BTN_RIGHT_SHOULDER),
            (sdl2.SDL_CONTROLLER_BUTTON_GUIDE, BTN_GUIDE),
            (sdl2.SDL_CONTROLLER_BUTTON_A, BTN_A),
            (sdl2.SDL_CONTROLLER_BUTTON_B, BTN_B),
            (sdl2.SDL_CONTROLLER_BUTTON_X, BTN_X),
            (sdl2.SDL_CONTROLLER_BUTTON_Y, BTN_Y),
        ]

        # Generic DirectInput button index fallback for unmapped off-brand pads
        self._raw_button_fallback = [
            (0, BTN_A),
            (1, BTN_B),
            (2, BTN_X),
            (3, BTN_Y),
            (4, BTN_LEFT_SHOULDER),
            (5, BTN_RIGHT_SHOULDER),
            (6, BTN_BACK),
            (7, BTN_START),
            (8, BTN_LEFT_THUMB),
            (9, BTN_RIGHT_THUMB),
        ]

        self._connect_if_available()

    def _get_device_guid(self, idx: int) -> str:
        guid = self.sdl2.SDL_JoystickGetDeviceGUID(idx)
        buf = ctypes.create_string_buffer(64)
        self.sdl2.SDL_JoystickGetGUIDString(guid, buf, len(buf))
        return buf.value.decode("utf-8", errors="replace")

    def _connect_if_available(self) -> bool:
        sdl2 = self.sdl2
        count = sdl2.SDL_NumJoysticks()
        if (count <= 0):
            return False

        idx = self.device_index if self.device_index < count else 0
        if (sdl2.SDL_IsGameController(idx) == sdl2.SDL_TRUE):
            ctrl = sdl2.SDL_GameControllerOpen(idx)
            if (ctrl):
                self.controller = ctrl
                name = "Unknown"
                controller_name = sdl2.SDL_GameControllerName(ctrl)
                if (controller_name):
                    name = controller_name.decode("utf-8", errors="replace")
                print(f"[capture] Connected SDL2 GameController #{idx}: {name}")
                return True

        # Fallback for unbranded pads
        joy = sdl2.SDL_JoystickOpen(idx)
        if (joy):
            self.raw_joystick = joy
            raw_name = sdl2.SDL_JoystickName(joy)
            name = raw_name.decode("utf-8", errors="replace") if raw_name else "Unknown"
            guid = self._get_device_guid(idx)
            print(
                f"[capture] Connected unmapped joystick #{idx}: {name} (GUID: {guid}). "
                "Using raw fallback — add a mapping in gamecontrollerdb.txt for exact layout."
            )
            return True

        return False

    def _apply_deadzone(self, value: int) -> int:
        return 0 if abs(value) < self.deadzone else value

    @staticmethod
    def _invert_axis(value: int) -> int:
        # SDL2 Y-axis is pos down, while vgamepad is pos up
        return max(-32768, min(32767, -value))

    @staticmethod
    def _scale_trigger(raw: int) -> int:
        clamped = max(0, min(32767, raw))
        return (clamped * 255) // 32767

    def _poll_mapped_controller(self) -> ControllerState:
        sdl2 = self.sdl2
        ctrl = self.controller

        buttons = 0
        for sdl_btn, mask in self._sdl_button_map:
            if (sdl2.SDL_GameControllerGetButton(ctrl, sdl_btn)):
                buttons |= mask

        lx = self._apply_deadzone(
            sdl2.SDL_GameControllerGetAxis(ctrl, sdl2.SDL_CONTROLLER_AXIS_LEFTX)
        )
        ly = self._apply_deadzone(
            self._invert_axis(
                sdl2.SDL_GameControllerGetAxis(ctrl, sdl2.SDL_CONTROLLER_AXIS_LEFTY)
            )
        )
        rx = self._apply_deadzone(
            sdl2.SDL_GameControllerGetAxis(ctrl, sdl2.SDL_CONTROLLER_AXIS_RIGHTX)
        )
        ry = self._apply_deadzone(
            self._invert_axis(
                sdl2.SDL_GameControllerGetAxis(ctrl, sdl2.SDL_CONTROLLER_AXIS_RIGHTY)
            )
        )
        lt = self._scale_trigger(
            sdl2.SDL_GameControllerGetAxis(ctrl, sdl2.SDL_CONTROLLER_AXIS_TRIGGERLEFT)
        )
        rt = self._scale_trigger(
            sdl2.SDL_GameControllerGetAxis(ctrl, sdl2.SDL_CONTROLLER_AXIS_TRIGGERRIGHT)
        )

        self.seq = (self.seq + 1) & 0xFFFF
        return ControllerState(self.seq, buttons, lx, ly, rx, ry, lt, rt)

    def _poll_raw_joystick(self) -> ControllerState:
        sdl2 = self.sdl2
        joy = self.raw_joystick

        num_buttons = sdl2.SDL_JoystickNumButtons(joy)
        buttons = 0
        for raw_idx, mask in self._raw_button_fallback:
            if ((raw_idx < num_buttons) and (sdl2.SDL_JoystickGetButton(joy, raw_idx))):
                buttons |= mask

        if (sdl2.SDL_JoystickNumHats(joy) > 0):
            hat = sdl2.SDL_JoystickGetHat(joy, 0)
            if (hat & sdl2.SDL_HAT_UP):
                buttons |= BTN_DPAD_UP
            if (hat & sdl2.SDL_HAT_DOWN):
                buttons |= BTN_DPAD_DOWN
            if (hat & sdl2.SDL_HAT_LEFT):
                buttons |= BTN_DPAD_LEFT
            if (hat & sdl2.SDL_HAT_RIGHT):
                buttons |= BTN_DPAD_RIGHT

        num_axes = sdl2.SDL_JoystickNumAxes(joy)
        axis = lambda i: sdl2.SDL_JoystickGetAxis(joy, i) if i < num_axes else 0
        lx = self._apply_deadzone(axis(0))
        ly = self._apply_deadzone(self._invert_axis(axis(1)))
        rx = self._apply_deadzone(axis(2))
        ry = self._apply_deadzone(self._invert_axis(axis(3)))
        lt = self._scale_trigger(axis(4)) if num_axes > 4 else 0
        rt = self._scale_trigger(axis(5)) if num_axes > 5 else 0

        self.seq = (self.seq + 1) & 0xFFFF
        return ControllerState(self.seq, buttons, lx, ly, rx, ry, lt, rt)

    def poll(self) -> Optional[ControllerState]:
        """Update SDL2 controller state and return a normalized ControllerState."""
        sdl2 = self.sdl2
        sdl2.SDL_GameControllerUpdate()
        sdl2.SDL_JoystickUpdate()

        if self.controller is not None:
            if (sdl2.SDL_GameControllerGetAttached(self.controller) != sdl2.SDL_TRUE):
                sdl2.SDL_GameControllerClose(self.controller)
                self.controller = None
            else:
                return self._poll_mapped_controller()

        if (self.raw_joystick is not None):
            if (sdl2.SDL_JoystickGetAttached(self.raw_joystick) != sdl2.SDL_TRUE):
                sdl2.SDL_JoystickClose(self.raw_joystick)
                self.raw_joystick = None
            else:
                return self._poll_raw_joystick()

        if (self._connect_if_available()):
            return (
                self._poll_mapped_controller()
                if self.controller is not None
                else self._poll_raw_joystick()
            )
        return None

    def close(self) -> None:
        if self.controller is not None:
            self.sdl2.SDL_GameControllerClose(self.controller)
            self.controller = None
        if self.raw_joystick is not None:
            self.sdl2.SDL_JoystickClose(self.raw_joystick)
            self.raw_joystick = None
        self.sdl2.SDL_Quit()


def run_udp_sender(
    host_ip: str,
    port: int,
    user_id: str,
    hz: int,
    mappings_file: Optional[str],
    positional_buttons: bool,
) -> None:
    """Guest/Host sender: polls physical controller and sends packets over UDP."""
    reader = PhysicalControllerReader(
        mappings_file=mappings_file,
        positional_buttons=positional_buttons,
    )
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    uid_bytes = user_id.encode("utf-8")
    header = bytes([len(uid_bytes)]) + uid_bytes
    interval = 1.0 / hz

    print(f"[sender] Streaming '{user_id}' controller input to {host_ip}:{port} at {hz} Hz")
    try:
        while True:
            t0 = time.monotonic()
            state = reader.poll()
            if state is not None:
                sock.sendto(header + state.pack(), (host_ip, port))
            sleep_for = interval - (time.monotonic() - t0)
            if (sleep_for > 0):
                time.sleep(sleep_for)
    except KeyboardInterrupt:
        pass
    finally:
        sock.close()
        reader.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Pass The Controller — Controller Input (PySDL2)"
    )
    parser.add_argument("--host-ip", default="127.0.0.1", help="Host IP to stream packets to")
    parser.add_argument("--port", type=int, default=5005, help="UDP port on the host")
    parser.add_argument("--user-id", default="guest1", help="Sender user ID")
    parser.add_argument("--hz", type=int, default=120, help="Polling rate in Hz (default: 120)")
    parser.add_argument(
        "--mappings-file",
        default=None,
        help="Optional path to SDL_GameControllerDB `gamecontrollerdb.txt` for third-party pads",
    )
    parser.add_argument(
        "--positional-buttons",
        action="store_true",
        help="Map Switch A/B and X/Y by physical position instead of printed labels",
    )
    args = parser.parse_args()

    run_udp_sender(
        host_ip=args.host_ip,
        port=args.port,
        user_id=args.user_id,
        hz=args.hz,
        mappings_file=args.mappings_file,
        positional_buttons=args.positional_buttons,
    )


if __name__ == "__main__":
    main()