import asyncio
import pytest
from fastapi.testclient import TestClient
from app.main import RoomSession, app, rooms

client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_rooms():
    rooms.clear()
    yield
    rooms.clear()


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "pass-the-controller-signaling"
    assert "active_rooms" in data


def test_room_status_nonexistent():
    response = client.get("/rooms/NONEXISTENT")
    assert response.status_code == 200
    data = response.json()
    assert data["exists"] is False


def test_websocket_room_lifecycle():
    room_code = "TESTROOM"
    with client.websocket_connect(f"/ws/{room_code}/player_1?username=Alice&is_host=true") as ws1:
        # Check that room state message was broadcast
        state1 = ws1.receive_json()
        assert state1["type"] == "room_state"
        assert state1["room_code"] == room_code
        assert state1["host_id"] == "player_1"
        assert state1["controller_holder"] == "player_1"

        # Connect second player
        with client.websocket_connect(f"/ws/{room_code}/player_2?username=Bob") as ws2:
            state2 = ws2.receive_json()
            assert state2["type"] == "room_state"
            # ws1 receives the broadcast that player 2 joined
            join_notice = ws1.receive_json()
            assert join_notice["type"] == "room_state"

            # Player 2 requests the controller
            ws2.send_json({"type": "request_controller"})
            queue_update1 = ws1.receive_json()
            queue_update2 = ws2.receive_json()
            assert queue_update1["type"] == "controller_queue_updated"
            assert queue_update2["type"] == "controller_queue_updated"
            assert "player_2" in queue_update1["controller_queue"]

            # Player 1 (Host) passes the controller to Player 2
            ws1.send_json({"type": "pass_controller", "target_id": "player_2"})
            pass_event2 = ws2.receive_json()
            assert pass_event2["type"] == "controller_passed"
            assert pass_event2["controller_holder"] == "player_2"

            # Host reclaims the controller
            ws1.send_json({"type": "reclaim_controller"})
            reclaim_event = ws2.receive_json()
            assert reclaim_event["type"] == "controller_reclaimed"
            assert reclaim_event["controller_holder"] == "player_1"



def test_health_check_reflects_active_rooms_and_users():
    with client.websocket_connect("/ws/HEALTHRM/p1?username=Alice&is_host=true") as ws1:
        ws1.receive_json()
        with client.websocket_connect("/ws/HEALTHRM/p2?username=Bob") as ws2:
            ws2.receive_json()
            ws1.receive_json()

            data = client.get("/health").json()
            assert data["active_rooms"] == 1
            assert data["total_users"] == 2

    after = client.get("/health").json()
    assert after["active_rooms"] == 0
    assert after["total_users"] == 0


def test_room_status_existing_and_case_insensitive():
    with client.websocket_connect("/ws/MixedCase/host1?username=Host") as ws1:
        ws1.receive_json()
        resp = client.get("/rooms/mixedcase")
        assert resp.status_code == 200
        data = resp.json()
        assert data["exists"] is True
        assert data["room_code"] == "MIXEDCASE"
        assert data["host_id"] == "host1"
        assert data["members_count"] == 1
        assert data["controller_holder"] == "host1"
        assert data["controller_queue"] == []


def test_webrtc_signaling_targeted_and_broadcast():
    with client.websocket_connect("/ws/WEBRTC1/p1?username=Host") as ws1:
        ws1.receive_json()
        with client.websocket_connect("/ws/WEBRTC1/p2?username=Guest") as ws2:
            ws2.receive_json()
            ws1.receive_json()

            # Targeted offer goes only to p2 with sender_id injected
            ws1.send_json({"type": "webrtc_offer", "target_id": "p2", "sdp": "offer-sdp"})
            offer = ws2.receive_json()
            assert offer["type"] == "webrtc_offer"
            assert offer["sender_id"] == "p1"
            assert offer["sdp"] == "offer-sdp"

            # Broadcast ICE candidate without target_id excludes sender
            ws2.send_json({"type": "ice_candidate", "candidate": "cand-1"})
            ice = ws1.receive_json()
            assert ice["type"] == "ice_candidate"
            assert ice["sender_id"] == "p2"
            assert ice["candidate"] == "cand-1"


def test_chat_message_and_invalid_json_handling():
    with client.websocket_connect("/ws/CHAT1/p1?username=Alice") as ws1:
        ws1.receive_json()
        with client.websocket_connect("/ws/CHAT1/p2?username=Bob") as ws2:
            ws2.receive_json()
            ws1.receive_json()

            # Invalid JSON and blank chat should be silently ignored
            ws1.send_text("not-valid-json{")
            ws1.send_json({"type": "chat_message", "text": "   "})

            # Valid chat broadcasts to all members
            ws1.send_json({"type": "chat_message", "text": "  hello world  "})
            msg1 = ws1.receive_json()
            msg2 = ws2.receive_json()
            assert msg1["type"] == "chat_message"
            assert msg1["text"] == "hello world"
            assert msg1["sender_id"] == "p1"
            assert msg1["username"] == "Alice"
            assert msg2["text"] == "hello world"


def test_controller_guards_and_disconnect_fallback():
    with client.websocket_connect("/ws/CTRL1/p1?username=Host") as ws1:
        ws1.receive_json()
        with client.websocket_connect("/ws/CTRL1/p2?username=Guest") as ws2:
            ws2.receive_json()
            ws1.receive_json()

            # Host (already holder) requesting controller is ignored; duplicate guest request is ignored
            ws1.send_json({"type": "request_controller"})
            ws2.send_json({"type": "request_controller"})
            ws1.receive_json()
            ws2.receive_json()
            ws2.send_json({"type": "request_controller"})  # duplicate

            # Non-host/non-holder cannot pass or reclaim
            ws2.send_json({"type": "pass_controller", "target_id": "p2"})
            ws2.send_json({"type": "reclaim_controller"})

            # Passing to nonexistent member is ignored
            ws1.send_json({"type": "pass_controller", "target_id": "nobody"})

            # Valid pass to p2
            ws1.send_json({"type": "pass_controller", "target_id": "p2"})
            passed = ws1.receive_json()
            ws2.receive_json()
            assert passed["type"] == "controller_passed"
            assert passed["controller_holder"] == "p2"

        # After p2 (controller_holder) disconnects, control returns to host
        leave_state = ws1.receive_json()
        assert leave_state["type"] == "room_state"
        assert leave_state["controller_holder"] == "p1"
        assert "Guest left the room" in leave_state["event"]


def test_queued_member_removed_on_disconnect():
    with client.websocket_connect("/ws/QUEUE1/p1?username=Host") as ws1:
        ws1.receive_json()
        with client.websocket_connect("/ws/QUEUE1/p2?username=Guest") as ws2:
            ws2.receive_json()
            ws1.receive_json()
            ws2.send_json({"type": "request_controller"})
            ws1.receive_json()
            ws2.receive_json()

        leave_state = ws1.receive_json()
        assert leave_state["controller_queue"] == []


def test_room_session_removes_dead_sockets_on_send_and_broadcast():
    class DeadWS:
        async def send_text(self, payload: str):
            raise RuntimeError("socket closed")

    session = RoomSession("DEAD1", "host")
    session.add_member("host", "Host", DeadWS(), is_host=True)
    session.add_member("guest", "Guest", DeadWS(), is_host=False)

    asyncio.run(session.send_to("guest", {"type": "ping"}))
    assert "guest" not in session.members

    asyncio.run(session.broadcast({"type": "ping"}))
    assert "host" not in session.members
