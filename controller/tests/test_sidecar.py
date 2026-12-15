import pytest
from agent_mock import MockGamepadHandler


def test_mock_handler_initial_state():
    handler = MockGamepadHandler()
    assert handler.total_packets == 0
    assert handler.current_state["triggers"]["LT"] == 0.0
    assert handler.current_state["triggers"]["RT"] == 0.0


def test_deadzone_clamping():
    handler = MockGamepadHandler(deadzone=0.1)
    # Inside deadzone
    assert handler.apply_deadzone(0.05) == 0.0
    assert handler.apply_deadzone(-0.09) == 0.0
    # Outside deadzone
    assert handler.apply_deadzone(0.5) == 0.5
    assert handler.apply_deadzone(-0.8) == -0.8
    # Boundary clamping
    assert handler.apply_deadzone(1.5) == 1.0
    assert handler.apply_deadzone(-1.5) == -1.0


def test_frame_processing():
    handler = MockGamepadHandler(deadzone=0.08)
    frame_payload = {
        "seq": 101,
        "buttons": {"A": 1, "B": 0, "X": 1},
        "triggers": {"LT": 0.5, "RT": 1.0},
        "axes": {"left_x": 0.04, "left_y": -0.85, "right_x": 0.9, "right_y": 0.02},
    }
    result = handler.process_frame(frame_payload)
    assert result["seq"] == 101
    assert "A" in result["pressed"]
    assert "X" in result["pressed"]
    assert "B" not in result["pressed"]
    assert result["triggers"]["RT"] == 1.0
    # Axis inside deadzone was zeroed
    assert result["axes"]["left_x"] == 0.0
    assert result["axes"]["right_y"] == 0.0
    # Axis outside deadzone was preserved
    assert result["axes"]["left_y"] == -0.85
    assert result["axes"]["right_x"] == 0.9
    assert handler.total_packets == 1


def test_reset():
    handler = MockGamepadHandler()
    handler.process_frame({"buttons": {"A": 1}})
    assert handler.current_state["buttons"].get("A") == 1
    handler.reset()
    assert handler.current_state["buttons"] == {}


import asyncio
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import agent_linux
import agent_mock
import agent_win


class FakeWebSocket:
    def __init__(self, messages, remote_address=("127.0.0.1", 55555)):
        self._messages = list(messages)
        self.remote_address = remote_address
        self.sent = []

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._messages:
            raise StopAsyncIteration
        return self._messages.pop(0)

    async def send(self, payload: str):
        self.sent.append(json.loads(payload))


def test_deadzone_exact_boundary():
    handler = MockGamepadHandler(deadzone=0.08)
    assert handler.apply_deadzone(0.0799) == 0.0
    assert handler.apply_deadzone(0.08) == 0.08
    assert handler.apply_deadzone(-0.08) == -0.08


def test_process_frame_defaults_seq_and_empty_payload():
    handler = MockGamepadHandler()
    res = handler.process_frame({})
    assert res["seq"] == 1
    assert res["pressed"] == []
    assert res["triggers"] == {}
    assert res["axes"] == {}


def test_mock_websocket_handler_protocol():
    handler = MockGamepadHandler()
    ws = FakeWebSocket(
        [
            "{bad json",
            json.dumps({"type": "gamepad_state", "buttons": {"A": 1}, "triggers": {"RT": 0.5}}),
            json.dumps({"type": "ping"}),
            json.dumps({"type": "reset"}),
        ]
    )
    asyncio.run(agent_mock.websocket_handler(ws, handler))
    assert handler.total_packets == 1
    assert ws.sent[0] == {"type": "pong", "driver": "mock", "status": "ready", "packets_received": 1}
    assert ws.sent[1] == {"type": "reset_ack"}


def test_linux_handler_missing_evdev_raises(monkeypatch):
    monkeypatch.setattr(agent_linux, "evdev", None)
    with pytest.raises(RuntimeError, match="python-evdev is not installed"):
        agent_linux.LinuxGamepadHandler()


def test_linux_handler_frame_reset_and_websocket(monkeypatch):
    fake_ecodes = SimpleNamespace(
        EV_KEY=1,
        EV_ABS=3,
        BTN_A=304,
        BTN_DPAD_UP=544,
        BTN_DPAD_DOWN=545,
        BTN_DPAD_LEFT=546,
        BTN_DPAD_RIGHT=547,
        ABS_X=0,
        ABS_Y=1,
        ABS_RX=3,
        ABS_RY=4,
        ABS_Z=2,
        ABS_RZ=5,
    )
    fake_ui = MagicMock()
    fake_evdev = SimpleNamespace(AbsInfo=lambda **kw: kw)
    monkeypatch.setattr(agent_linux, "evdev", fake_evdev)
    monkeypatch.setattr(agent_linux, "e", fake_ecodes)
    monkeypatch.setattr(agent_linux, "UInput", MagicMock(return_value=fake_ui), raising=False)
    monkeypatch.setattr(agent_linux, "BUTTON_MAP", {"A": fake_ecodes.BTN_A})

    handler = agent_linux.LinuxGamepadHandler(deadzone=0.1)
    handler.process_frame(
        {
            "buttons": {"A": 1, "DPAD_UP": 1},
            "triggers": {"LT": 0.5, "RT": 1.0},
            "axes": {"left_x": 0.05, "left_y": 1.0, "right_x": -1.0, "right_y": -0.5},
        }
    )
    fake_ui.write.assert_any_call(fake_ecodes.EV_KEY, fake_ecodes.BTN_A, 1)
    fake_ui.write.assert_any_call(fake_ecodes.EV_KEY, fake_ecodes.BTN_DPAD_UP, 1)
    fake_ui.write.assert_any_call(fake_ecodes.EV_ABS, fake_ecodes.ABS_Z, 127)
    fake_ui.write.assert_any_call(fake_ecodes.EV_ABS, fake_ecodes.ABS_RZ, 255)
    fake_ui.write.assert_any_call(fake_ecodes.EV_ABS, fake_ecodes.ABS_X, 0)
    fake_ui.write.assert_any_call(fake_ecodes.EV_ABS, fake_ecodes.ABS_Y, -32767)
    assert fake_ui.syn.called

    ws = FakeWebSocket(
        [
            "bad-json",
            json.dumps({"type": "gamepad_state", "buttons": {"A": 0}}),
            json.dumps({"type": "ping"}),
            json.dumps({"type": "reset"}),
        ]
    )
    asyncio.run(agent_linux.websocket_handler(ws, handler))
    assert ws.sent[0] == {"type": "pong", "driver": "linux_uinput", "status": "active"}
    assert ws.sent[1] == {"type": "reset_ack"}


def test_windows_handler_missing_vgamepad_raises(monkeypatch):
    monkeypatch.setattr(agent_win, "vg", None)
    with pytest.raises(RuntimeError, match="vgamepad is not installed"):
        agent_win.WindowsGamepadHandler()


def test_windows_handler_frame_reset_and_websocket(monkeypatch):
    fake_gamepad = MagicMock()
    fake_vg = SimpleNamespace(VX360Gamepad=MagicMock(return_value=fake_gamepad))
    monkeypatch.setattr(agent_win, "vg", fake_vg)
    monkeypatch.setattr(agent_win, "BUTTON_MAP", {"A": 0x1000, "B": 0x2000})

    handler = agent_win.WindowsGamepadHandler(deadzone=0.1)
    handler.process_frame(
        {
            "buttons": {"A": 1, "B": 0},
            "triggers": {"LT": 0.25, "RT": 1.0},
            "axes": {"left_x": 0.05, "left_y": -0.75, "right_x": 0.5, "right_y": 1.5},
        }
    )
    fake_gamepad.press_button.assert_called_once_with(0x1000)
    fake_gamepad.release_button.assert_called_once_with(0x2000)
    fake_gamepad.left_trigger_float.assert_called_once_with(value_float=0.25)
    fake_gamepad.right_trigger_float.assert_called_once_with(value_float=1.0)
    fake_gamepad.left_joystick_float.assert_called_once_with(x_value_float=0.0, y_value_float=-0.75)
    fake_gamepad.right_joystick_float.assert_called_once_with(x_value_float=0.5, y_value_float=1.0)
    assert fake_gamepad.update.called

    ws = FakeWebSocket(
        [
            "bad-json",
            json.dumps({"type": "gamepad_state", "buttons": {"A": 0}}),
            json.dumps({"type": "ping"}),
            json.dumps({"type": "reset"}),
        ]
    )
    asyncio.run(agent_win.websocket_handler(ws, handler))
    assert ws.sent[0] == {"type": "pong", "driver": "vgamepad_xinput", "status": "active"}
    assert ws.sent[1] == {"type": "reset_ack"}
