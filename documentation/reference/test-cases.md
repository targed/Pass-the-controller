# Project Test Cases and Verification Report

This document covers Section 6 of the capstone rubric: major test cases across the signaling service, controller daemons, SQLite database layer, and Electron/React client, along with observed results and defects resolved during testing.

## Test Execution Summary

| Component | Test Suite | Tests | Status | Coverage / Build | Command |
| :--- | :--- | :---: | :---: | :--- | :--- |
| Signaling | `signaling/tests/test_signaling.py` | 10 | Passed | 100% of `signaling/app/main.py` | `PYTHONPATH=signaling pytest signaling/tests -v --cov=app` |
| Controller | `controller/tests/test_sidecar.py` | 11 | Passed | 80% across `agent_mock`, `agent_linux`, `agent_win` | `PYTHONPATH=controller pytest controller/tests -v --cov=agent_mock --cov=agent_linux --cov=agent_win` |
| Database | `database/tests/*.py` | 8 | Passed | 92% across `database/` (100% on all 11 models) | `PYTHONPATH=. pytest database/tests -v --cov=database` |
| Client | `client/src/__tests__/*.test.*` | 7 | Passed | 3 test files + `tsc && vite build` exit 0 | `cd client && npm test && npm run build` |

## 1. Signaling Service Test Cases (`signaling/`)

| ID | Test Name | Category | Objective / Input / Precondition | Expected Result | Actual Result |
| :--- | :--- | :--- | :--- | :--- | :--- |
| SIG-01 | `test_health_check` | Normal | Send `GET /health` with no active rooms. | Returns HTTP 200 with `status: "healthy"`, `service: "pass-the-controller-signaling"`, and `active_rooms`. | Passed (HTTP 200) |
| SIG-02 | `test_health_check_reflects_active_rooms_and_users` | Integration | Connect two WebSocket clients to `HEALTHRM`, query `GET /health`, then disconnect both. | `active_rooms == 1` and `total_users == 2` while connected; both drop to `0` after teardown. | Passed |
| SIG-03 | `test_room_status_nonexistent` | Boundary | Send `GET /rooms/NONEXISTENT`. | Returns HTTP 200 with `{"exists": false}`. | Passed |
| SIG-04 | `test_room_status_existing_and_case_insensitive` | Boundary | Create room `MixedCase` via WebSocket, then query `GET /rooms/mixedcase`. | Returns `exists: true` and `room_code: "MIXEDCASE"` with host and queue state. | Passed |
| SIG-05 | `test_websocket_room_lifecycle` | Integration | Host (`player_1`) and guest (`player_2`) join `TESTROOM`; guest requests controller; host passes and then reclaims controller. | Broadcasts `room_state`, `controller_queue_updated`, `controller_passed`, and `controller_reclaimed` in order. | Passed |
| SIG-06 | `test_webrtc_signaling_targeted_and_broadcast` | Integration | Send `webrtc_offer` with `target_id="p2"` and `ice_candidate` without `target_id`. | Offer reaches only `p2`; ICE candidate broadcasts to `p1` (excluding `p2`), both with `sender_id` set. | Passed |
| SIG-07 | `test_chat_message_and_invalid_json_handling` | Invalid/Error | Send malformed JSON (`not-valid-json{`), blank chat (`"   "`), and valid chat (`"  hello world  "`). | Malformed JSON and blank text are ignored without closing the socket; valid text is trimmed and broadcast. | Passed |
| SIG-08 | `test_controller_guards_and_disconnect_fallback` | Invalid/Error | Holder requests controller; non-host tries `pass_controller` and `reclaim_controller`; host passes to unknown target; active holder disconnects. | Unauthorized or invalid actions are ignored; when holder `p2` disconnects, control reverts to `host_id` (`p1`). | Passed |
| SIG-09 | `test_queued_member_removed_on_disconnect` | Boundary | Queued guest `p2` disconnects before receiving the controller. | `p2` is removed from `controller_queue` and remaining members receive updated `room_state`. | Passed |
| SIG-10 | `test_room_session_removes_dead_sockets_on_send_and_broadcast` | Invalid/Error | Call `send_to` and `broadcast` on `RoomSession` members whose `send_text` raises `RuntimeError`. | Dead clients are removed from `active_connections` and `members` without crashing. | Passed |

## 2. Controller Daemon Test Cases (`controller/`)

| ID | Test Name | Category | Objective / Input / Precondition | Expected Result | Actual Result |
| :--- | :--- | :--- | :--- | :--- | :--- |
| CTL-01 | `test_mock_handler_initial_state` | Normal | Instantiate `MockGamepadHandler()`. | `total_packets == 0` and triggers default to `0.0`. | Passed |
| CTL-02 | `test_deadzone_clamping` | Boundary | Pass `0.05`, `-0.09`, `0.5`, `-0.8`, `1.5`, `-1.5` with `deadzone=0.1`. | Values inside deadzone become `0.0`; values beyond `[-1.0, 1.0]` clamp to `-1.0` or `1.0`. | Passed |
| CTL-03 | `test_deadzone_exact_boundary` | Boundary | Pass `0.0799`, `0.08`, and `-0.08` with `deadzone=0.08`. | `0.0799` zeroes to `0.0`; `0.08` and `-0.08` are preserved. | Passed |
| CTL-04 | `test_frame_processing` | Normal | Process frame `seq=101` with buttons, triggers, and axes. | Pressed buttons list includes `A` and `X` (not `B`), small axes zero out, `total_packets == 1`. | Passed |
| CTL-05 | `test_process_frame_defaults_seq_and_empty_payload` | Boundary | Call `process_frame({})` with missing keys. | `seq` defaults to `1` and `pressed`, `triggers`, `axes` default to empty collections. | Passed |
| CTL-06 | `test_reset` | Normal | Process button press, then call `handler.reset()`. | `current_state["buttons"]` resets to `{}`. | Passed |
| CTL-07 | `test_mock_websocket_handler_protocol` | Integration | Feed invalid JSON, `gamepad_state`, `ping`, and `reset` to `agent_mock.websocket_handler`. | Invalid JSON is skipped; `ping` returns `pong` (`driver="mock"`); `reset` returns `reset_ack`. | Passed |
| CTL-08 | `test_linux_handler_missing_evdev_raises` | Invalid/Error | Instantiate `LinuxGamepadHandler` with `evdev = None`. | Raises `RuntimeError` noting `python-evdev is not installed`. | Passed |
| CTL-09 | `test_linux_handler_frame_reset_and_websocket` | Integration | Stub `evdev`/`UInput`/`ecodes`; send `gamepad_state`, `ping`, and `reset` to `agent_linux`. | Writes expected `EV_KEY` and scaled `EV_ABS` (`0..255`, `-32767..32767`) events, calls `syn()`, and replies `pong`/`reset_ack`. | Passed |
| CTL-10 | `test_windows_handler_missing_vgamepad_raises` | Invalid/Error | Instantiate `WindowsGamepadHandler` with `vg = None`. | Raises `RuntimeError` noting `vgamepad is not installed`. | Passed |
| CTL-11 | `test_windows_handler_frame_reset_and_websocket` | Integration | Stub `vgamepad.VX360Gamepad`; send `gamepad_state`, `ping`, and `reset` to `agent_win`. | Calls `press_button`, `release_button`, trigger/joystick float methods, `update()`, and replies `pong`/`reset_ack`. | Passed |

## 3. Database Layer Test Cases (`database/`)

All database tests run against an isolated in-memory SQLite database (`sqlite:///:memory:`) with `PRAGMA foreign_keys=ON`, except `DB-01`, which verifies `init_db()` and `get_session()` against a temporary file.

| ID | Test Name | Category | Objective / Input / Precondition | Expected Result | Actual Result |
| :--- | :--- | :--- | :--- | :--- | :--- |
| DB-01 | `test_init_db_and_get_session_enables_foreign_keys` | Integration | Call `init_db()` on a temporary SQLite path and inspect `PRAGMA foreign_keys`. | Database file is created and `PRAGMA foreign_keys` returns `1`. | Passed |
| DB-02 | `test_user_repo_crud_and_missing_user_errors` | Normal / Invalid | Test `UserRepo` getters, updates, `ValueError` on missing user, and cascading `delete_user`. | Creates user + `UserSettings`, updates fields, raises `ValueError` when no user exists, and deletes cleanly. | Passed |
| DB-03 | `test_user_settings_repo_crud_and_boundaries` | Normal / Invalid | Call `create_userSettings` with no user, then create user and update display name, notifications, and volume. | Raises `ValueError` without a parent user; persists updates once user exists. | Passed |
| DB-04 | `test_roles_permissions_and_role_permissions_repos` | Normal | Create, read, rename, assign, and delete roles, permissions, and role-permission mappings. | All CRUD operations succeed and missing deletes return `False`. | Passed |
| DB-05 | `test_room_room_settings_and_room_member_repos` | Integration | Create room, inspect default `RoomSettings` (`max_member_limit=10`, `is_open=1`), toggle settings, add/mute/promote/kick member, delete room. | Settings update accurately, `set_controlHolder` updates holder, and `kick_roomMember`/`delete_room` return `True` then `False`. | Passed |
| DB-06 | `test_room_member_foreign_key_rejects_invalid_room` | Invalid/Error | Call `create_roomMembership` with nonexistent `roomID="NO_SUCH_ROOM"`. | Rejects insertion with `ValueError` or `IntegrityError`. | Passed |
| DB-07 | `test_known_peer_and_host_ban_repos` | Normal | Create local user, add `KnownPeer`, ban peer in `HostBan`, update ban reason, then delete ban and peer. | Timestamps and `ban_reason` persist and delete cleanly. | Passed |
| DB-08 | `test_friends_list_repo_lifecycle` | Normal / Invalid | Add friend without local user (`ValueError`), then add incoming `PENDING` friend, accept, and delete. | `get_pending_request` returns incoming pending row; `get_friendsList` returns row only after status becomes `ACCEPTED`. | Passed |

## 4. Client Test Cases (`client/`)

| ID | Test Name | Category | Objective / Input / Precondition | Expected Result | Actual Result |
| :--- | :--- | :--- | :--- | :--- | :--- |
| CLI-01 | `useSignaling > connects, processes room/queue/chat events, and sends commands` | Integration | Mount `useSignaling` with mocked `WebSocket`; simulate `room_state`, `controller_queue_updated`, `controller_passed`, `chat_message`, and `onclose`; invoke outbound helpers. | State updates match inbound events, outbound JSON payloads match signaling protocol, and `connected` toggles cleanly. | Passed |
| CLI-02 | `useSignaling > skips connecting when roomCode or clientId is empty` | Boundary | Mount `useSignaling` with `roomCode=""`. | No `WebSocket` connection is opened. | Passed |
| CLI-03 | `useGamepad > reads connected gamepad buttons, triggers, and inverted Y axes` | Normal | Mock `navigator.getGamepads()` and `requestAnimationFrame` with button `A` pressed, triggers `0.25`/`0.9`, and Y axes `-0.75`/`0.5`. | Hook normalizes buttons/triggers, inverts Y axes (`0.75`/`-0.5`), invokes `onFrame`, and cancels animation frame on unmount. | Passed |
| CLI-04 | `useGamepad > defaults to disconnected when no gamepad is present` | Boundary | Mock `navigator.getGamepads()` returning `[]`. | `connected` stays `false` with `"No Gamepad Detected"`. | Passed |
| CLI-05 | `GamepadVisualizer renders disconnected and active token holder states` | Normal | Render `GamepadVisualizer` disconnected, then connected with `isTokenHolder={true}`. | Displays `"No Gamepad Detected"` first, then `"INPUT ACTIVE (YOU CONTROL GAME)"`. | Passed |
| CLI-06 | `ChatPanel renders messages, trims input, and ignores blank submissions` | Invalid/Error | Submit whitespace `"   "` then `"  Yes!  "` in `ChatPanel`. | Blank submit does not call `onSendMessage`; valid submit trims to `"Yes!"`. | Passed |
| CLI-07 | `MemberQueueSidebar handles request, pass, and reclaim actions` | Normal | Render `MemberQueueSidebar` as host while `p2` holds controller and click `Reclaim`. | Invokes `onReclaimController` once. | Passed |

## 5. Important Defects and Fixes

1. **CI Pipeline `ModuleNotFoundError` (`app` and `agent_mock`):**
   - **Defect:** After `sidecar/` was renamed to `controller/`, CI still failed during pytest collection with `ModuleNotFoundError: No module named 'app'` and `No module named 'agent_mock'` because `pytest` was invoked from the repository root without `PYTHONPATH`.
   - **Fix:** Updated `.github/workflows/ci.yml` and `package.json` to run `PYTHONPATH=signaling pytest signaling/tests -v`, `PYTHONPATH=controller pytest controller/tests -v`, and `PYTHONPATH=. pytest database/tests -v`, plus `npm test` in `client/`.
2. **Stale `sidecar/` Documentation and Test Commands:**
   - **Defect:** `README.md` and `documentation/` still referenced `sidecar/` paths, omitted `database/` setup/tests, and contained a broken link to `Docs/Platform and Developer Experience Strategy.md`.
   - **Fix:** Updated `README.md`, `getting-started.md`, `developer-workflows.md`, and `architecture-and-specs.md` to reference `controller/` and `database/`, and corrected the `Docs/Project Docs/` link.
3. **Database Session Autoflush Behavior Observed During Testing:**
   - **Finding:** `database/database.py` configures `Session` with `autoflush=False`. Repository methods that call `session.add(...)` or mutate attributes without calling `session.commit()` require the caller to flush or commit before querying those changes in the same session.
   - **Resolution:** Documented this contract in repository tests (`db_session.commit()` between write and verification queries) and verified `HostBan` uses `ban_reason` and `RoomSettings` defaults `max_member_limit` to `10`.
