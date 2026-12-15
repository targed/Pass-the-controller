# AI Disclaimer: AI was used to help write the code, but we have
# confirmed the reasoning in it and verified the outcome. This is
# listed as a Capstone Rule.
from __future__ import annotations

import argparse
import socket
import sys
import threading
import time
from typing import Optional

from controller_input import (
    BTN_A,
    BTN_B,
    BTN_BACK,
    BTN_DPAD_DOWN,
    BTN_DPAD_LEFT,
    BTN_DPAD_RIGHT,
    BTN_DPAD_UP,
    BTN_GUIDE,
    BTN_LEFT_SHOULDER,
    BTN_LEFT_THUMB,
    BTN_RIGHT_SHOULDER,
    BTN_RIGHT_THUMB,
    BTN_START,
    BTN_X,
    BTN_Y,
    BUTTON_NAMES,
    HOST_OVERRIDE_INPUT,
    PACKET_SIZE,
    ControllerState,
    PhysicalControllerReader,
    is_newer_seq,
)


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

            if (sender_id != self.holder_id):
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
                if names:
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
                if (dry_run and applied and (t0 - last_log) > 0.5):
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
    """ Listens for UDP packets. """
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


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Pass The Controller — Controller Output (vgamepad)"
    )
    parser.add_argument(
        "--mode",
        choices=("local", "host"),
        default="host",
        help="Run loopback (`local`) or UDP receiver (`host`).",
    )
    parser.add_argument("--port", type=int, default=5005, help="UDP port to listen on (`host` mode)")
    parser.add_argument("--hz", type=int, default=120, help="Polling rate in Hz (`local` mode)")
    parser.add_argument(
        "--mappings-file",
        default=None,
        help="Optional path to SDL_GameControllerDB `gamecontrollerdb.txt` (`local` mode)",
    )
    parser.add_argument(
        "--positional-buttons",
        action="store_true",
        help="Map Switch A/B and X/Y by physical position (`local` mode)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run host without opening vgamepad (useful without ViGEmBus installed)",
    )
    args = parser.parse_args()

    if (args.mode == "local"):
        run_local_mode(
            hz=args.hz,
            dry_run=args.dry_run,
            mappings_file=args.mappings_file,
            positional_buttons=args.positional_buttons,
        )
    else:
        run_udp_host(port=args.port, dry_run=args.dry_run)


if __name__ == "__main__":
    main()