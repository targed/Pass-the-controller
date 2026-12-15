from __future__ import annotations

import argparse
import ctypes
import os
import socket
import struct
import sys
import threading
import time
from dataclasses import dataclass
from typing import Optional

# ---------------------------------------------------------------------------
# 1. Canonical 14-Byte Binary Packet Codec
# ---------------------------------------------------------------------------
# Big-endian fixed struct:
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
        if len(raw) != PACKET_SIZE:
            raise ValueError(f"Expected {PACKET_SIZE}-byte packet, got {len(raw)}")
        return cls(*struct.unpack(PACKET_FMT, raw))


def is_newer_seq(seq: int, last_seq: int) -> bool:
    """Return True if `seq` is newer than `last_seq` with uint16 wraparound."""
    if last_seq < 0:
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
            raise RuntimeError(f"SDL_Init failed: {sdl2.SDL_GetError().decode("utf-8", errors="replace")}")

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
        if count <= 0:
            return False

        idx = self.device_index if self.device_index < count else 0
        if sdl2.SDL_IsGameController(idx) == sdl2.SDL_TRUE:
            ctrl = sdl2.SDL_GameControllerOpen(idx)
            if ctrl:
                self.controller = ctrl
                name = "Unknown"
                controller_name = sdl2.SDL_GameControllerName(ctrl)
                if (controller_name):
                    name = controller_name.decode("utf-8", errors="replace")
                print(f"[capture] Connected SDL2 GameController #{idx}: {name}")
                return True

        # Fallback for unbranded / unmapped DirectInput pads
        joy = sdl2.SDL_JoystickOpen(idx)
        if joy:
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

        if sdl2.SDL_JoystickNumHats(joy) > 0:
            hat = sdl2.SDL_JoystickGetHat(joy, 0)
            if hat & sdl2.SDL_HAT_UP:
                buttons |= BTN_DPAD_UP
            if hat & sdl2.SDL_HAT_DOWN:
                buttons |= BTN_DPAD_DOWN
            if hat & sdl2.SDL_HAT_LEFT:
                buttons |= BTN_DPAD_LEFT
            if hat & sdl2.SDL_HAT_RIGHT:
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
            if sdl2.SDL_GameControllerGetAttached(self.controller) != sdl2.SDL_TRUE:
                sdl2.SDL_GameControllerClose(self.controller)
                self.controller = None
            else:
                return self._poll_mapped_controller()

        if (self.raw_joystick is not None):
            if sdl2.SDL_JoystickGetAttached(self.raw_joystick) != sdl2.SDL_TRUE:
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


class VirtualControllerHost:
    """ Oversees host commands and control. """

    def __init__(
        self,
        host_user_id: str = "host",
        watchdog_timeout_s: float = 0.25,
        dry_run: bool = False,
    ):
        self.host_id = host_user_id
        self.holder_id = host_user_id
        self.watchdog_timeout_s = watchdog_timeout_s
        self.dry_run = dry_run

        self._lock = threading.Lock()
        self._last_seq = -1
        self._last_packet_ts = time.monotonic()
        self._is_neutral = True
        self._prev_buttons = 0

        self.vg = None
        self.pad = None
        self._xusb_button_map = {}

        if not (dry_run):
            import vgamepad as vg

            self.vg = vg
            self.pad = vg.VX360Gamepad()
            self._xusb_button_map = {
                BTN_DPAD_UP: vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_UP,
                BTN_DPAD_DOWN: vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_DOWN,
                BTN_DPAD_LEFT: vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_LEFT,
                BTN_DPAD_RIGHT: vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_RIGHT,
                BTN_START: vg.XUSB_BUTTON.XUSB_GAMEPAD_START,
                BTN_BACK: vg.XUSB_BUTTON.XUSB_GAMEPAD_BACK,
                BTN_LEFT_THUMB: vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_THUMB,
                BTN_RIGHT_THUMB: vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_THUMB,
                BTN_LEFT_SHOULDER: vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_SHOULDER,
                BTN_RIGHT_SHOULDER: vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_SHOULDER,
                BTN_GUIDE: vg.XUSB_BUTTON.XUSB_GAMEPAD_GUIDE,
                BTN_A: vg.XUSB_BUTTON.XUSB_GAMEPAD_A,
                BTN_B: vg.XUSB_BUTTON.XUSB_GAMEPAD_B,
                BTN_X: vg.XUSB_BUTTON.XUSB_GAMEPAD_X,
                BTN_Y: vg.XUSB_BUTTON.XUSB_GAMEPAD_Y,
            }
            print("[host] Virtual Xbox 360 gamepad created via vgamepad.")
        else:
            print("[host] Dry-run enabled (no virtual gamepad driver opened).")

    def pass_to(self, target_user_id: str) -> None:
        with self._lock:
            prev = self.holder_id
            self.holder_id = target_user_id
            self._last_seq = -1
            self._last_packet_ts = time.monotonic()
            self._reset_neutral_locked()
            print(f"[authority] Control passed: {prev} -> {target_user_id}")

    def host_override(self) -> None:
        self.pass_to(self.host_id)
        print("[authority] Host override triggered.")

    def _reset_neutral_locked(self) -> None:
        if self.pad is not None:
            self.pad.reset()
            self.pad.update()
        self._is_neutral = True
        self._prev_buttons = 0

    def on_input_packet(self, sender_id: str, raw_packet: bytes) -> bool:
        """
       Process receiving a packet.
        """
        state = ControllerState.unpack(raw_packet)

        with self._lock:
            if (sender_id != self.holder_id):
                return False
            
            # Host can always reclaim control with override input
            if (
                sender_id == self.host_id
                and self.holder_id != self.host_id
                and (state.buttons & HOST_OVERRIDE_INPUT) == HOST_OVERRIDE_INPUT
            ):
                self.holder_id = self.host_id
                self._last_seq = -1
                self._reset_neutral_locked()
                print("[authority] Host override input detected — control reclaimed!")
                return False

            if not (is_newer_seq(state.seq, self._last_seq)):
                return False

            self._last_seq = state.seq
            self._last_packet_ts = time.monotonic()
            self._is_neutral = False

            newly_pressed = state.buttons & ~self._prev_buttons
            self._prev_buttons = state.buttons

            if sender_id != self.host_id and newly_pressed:
                names = [name for mask, name in BUTTON_NAMES.items() if newly_pressed & mask]
                print(f"[{sender_id}] Pressed: {', '.join(names)}", flush=True)
            
            if self.pad is not None:
                self.pad.reset()
                for mask, xusb_btn in self._xusb_button_map.items():
                    if state.buttons & mask:
                        self.pad.press_button(button=xusb_btn)
                self.pad.left_joystick(x_value=state.lx, y_value=state.ly)
                self.pad.right_joystick(x_value=state.rx, y_value=state.ry)
                self.pad.left_trigger(value=state.lt)
                self.pad.right_trigger(value=state.rt)
                self.pad.update()
            return True


    def close(self) -> None:
        with self._lock:
            self._reset_neutral_locked()



def _console_control_loop(host: VirtualControllerHost, stop_event: threading.Event) -> None:
    """ Code for passing and interacting with the controller """
    print(
        "\nCommands:\n"
        "  pass <user_id>  — Pass controller to another player (ex: `pass guest`)\n"
        "  override        — Reclaim controller as host\n"
        "  status          — Show current controller holder\n"
        "  quit            — Exit prototype\n"
    )
    while not (stop_event.is_set()):
        try:
            line = sys.stdin.readline()
        except EOFError:
            break
        if not (line):
            break
        parts = line.strip().split()
        if not (parts):
            continue
        
        cmd = parts[0].lower()
        if (cmd == "pass" and len(parts) == 2):
            host.pass_to(parts[1])
        elif (cmd == "override"):
            host.host_override()
        elif (cmd == "status"):
            print(f"[status] host={host.host_id}, holder={host.holder_id}")
        elif (cmd in ("quit", "exit")):
            stop_event.set()
            break
        else:
            print("Unknown command. Try: pass <user_id> | override | status | quit")


def run_local_mode(
    hz: int,
    dry_run: bool,
    mappings_file: Optional[str],
    positional_buttons: bool,
) -> None:
    """ For running code locally, mainly for testing purposes """
    reader = PhysicalControllerReader(
        mappings_file=mappings_file,
        positional_buttons=positional_buttons,
    )
    host = VirtualControllerHost(host_user_id="host", dry_run=dry_run)
    stop_event = threading.Event()

    ctrl_thread = threading.Thread(
        target=_console_control_loop, args=(host, stop_event), daemon=True
    )
    ctrl_thread.start()

    interval = 1.0 / hz
    last_log = 0.0
    try:
        while not (stop_event.is_set()):
            t0 = time.monotonic()
            state = reader.poll()
            if state is not None:
                applied = host.on_input_packet("host", state.pack())
                if dry_run and applied and (t0 - last_log) > 0.5:
                    print(f"[dry-run] applied {state}")
                    last_log = t0
            sleep_for = interval - (time.monotonic() - t0)
            if (sleep_for > 0):
                time.sleep(sleep_for)
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        host.close()
        reader.close()


def run_udp_host(port: int, dry_run: bool) -> None:
    """ Listens for UDP pakcets. """
    host = VirtualControllerHost(host_user_id="host", dry_run=dry_run)
    stop_event = threading.Event()
    ctrl_thread = threading.Thread(
        target=_console_control_loop, args=(host, stop_event), daemon=True
    )
    ctrl_thread.start()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", port))
    sock.settimeout(0.05)
    print(f"[host] Listening for UDP controller packets on 0.0.0.0:{port}")

    try:
        while not (stop_event.is_set()):
            try:
                datagram, _addr = sock.recvfrom(128)
            except socket.timeout:
                continue

            if (len(datagram) < 1 + PACKET_SIZE):
                continue
            uid_len = datagram[0]
            if (len(datagram) != 1 + uid_len + PACKET_SIZE):
                continue
            sender_id = datagram[1 : 1 + uid_len].decode("utf-8", errors="ignore")
            payload = datagram[1 + uid_len :]
            host.on_input_packet(sender_id, payload)
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        sock.close()
        host.close()


def run_udp_sender(
    host_ip: str,
    port: int,
    user_id: str,
    hz: int,
    mappings_file: Optional[str],
    positional_buttons: bool,
) -> None:
    """Guest/Host sender: polls physical controller and streams 14-byte packets over UDP."""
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
            if sleep_for > 0:
                time.sleep(sleep_for)
    except KeyboardInterrupt:
        pass
    finally:
        sock.close()
        reader.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Pass The Controller local Python prototype (PySDL2 + vgamepad)"
    )
    parser.add_argument(
        "--mode",
        choices=("local", "host", "sender"),
        default="local",
        help="Run loopback (`local`), UDP receiver (`host`), or UDP streamer (`sender`).",
    )
    parser.add_argument("--host-ip", default="127.0.0.1", help="Host IP for `sender` mode")
    parser.add_argument("--port", type=int, default=5005, help="UDP port for host/sender modes")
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
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run host without opening vgamepad (useful without ViGEmBus installed)",
    )
    args = parser.parse_args()

    if args.mode == "local":
        run_local_mode(
            hz=args.hz,
            dry_run=args.dry_run,
            mappings_file=args.mappings_file,
            positional_buttons=args.positional_buttons,
        )
    elif args.mode == "host":
        run_udp_host(port=args.port, dry_run=args.dry_run)
    else:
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