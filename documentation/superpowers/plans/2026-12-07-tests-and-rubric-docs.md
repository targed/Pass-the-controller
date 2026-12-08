# Tests & Rubric Documentation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build comprehensive automated test suites across `signaling/`, `controller/`, `database/`, and `client/`, and update repository documentation in place to satisfy Capstone Rubric Section 6 (Project Test Cases) and Section 7 (Install / Run / README File).

**Architecture:** Expand `pytest` suites for `signaling/` (FastAPI `TestClient` + WebSocket), `controller/` (`MockGamepadHandler`, `LinuxGamepadHandler`, `WindowsGamepadHandler`, and WebSocket handlers with OS driver boundaries stubbed), and `database/` (in-memory SQLite with `PRAGMA foreign_keys=ON` across all 11 repositories). Add `vitest` + `@testing-library/react` for `client/`, update `.github/workflows/ci.yml` and root `package.json`, and update `README.md` and `documentation/` in place using Diátaxis and Humanizer rules.

**Tech Stack:** Python 3.11+ (`pytest`, `pytest-cov`, `fastapi`, `httpx`, `websockets`, `sqlalchemy>=2.0`), TypeScript / React 19 (`vitest`, `@testing-library/react`, `jsdom`), Markdown.

## Global Constraints

- Follow `/test-driven-development`, `/python-testing-patterns`, and `/pytest-coverage` for Python tests.
- Keep diffs minimal and focused (`/ponytail`); do not modify unrelated production logic unless a real bug is uncovered and documented.
- Update only the two requested rubric areas: Section 6 (Project Test Cases) and Section 7 (Install / Run / README File). Do not generate Sections 1–5 or 8.
- Apply `/documentation-writer` (Diátaxis) and `/humanizer` to all new and edited documentation prose.
- Verify every test suite and build command fresh before claiming completion (`/verification-before-completion`).

---

### Task 1: Set Up Local Test & Coverage Environment

**Files:**
- Modify: `signaling/requirements.txt` (add `pytest-cov` if needed, or install in `.venv`)
- Modify: `client/package.json` (add `vitest`, `@testing-library/react`, `@testing-library/jest-dom`, `jsdom`, `"test": "vitest run"`)

- [ ] **Step 1: Create Python `.venv` with project dependencies + `pytest-cov`**

Run:
```bash
python3 -m venv --system-site-packages .venv
.venv/bin/python -m ensurepip --upgrade
.venv/bin/pip install -r signaling/requirements.txt -r controller/requirements.txt -r database/requirements.txt pytest-cov
```
Expected: `.venv/bin/pytest --cov --version` succeeds and `sqlalchemy` imports cleanly.

- [ ] **Step 2: Add `vitest` test dependencies and script to `client/package.json`**

Edit `client/package.json` to add `"test": "vitest run"` under `"scripts"`, and `vitest`, `@testing-library/react`, `@testing-library/jest-dom`, `jsdom` under `"devDependencies"`, then run:
```bash
cd client && npm install
```
Expected: `npx vitest --version` succeeds.

---

### Task 2: Expand `signaling/` Test Suite to Full Coverage

**Files:**
- Modify: `signaling/tests/test_signaling.py`
- Source: `signaling/app/main.py`

- [ ] **Step 1: Add unit and WebSocket integration tests in `signaling/tests/test_signaling.py`**

Cover every route and branch in `signaling/app/main.py`:
- `test_health_check_reflects_active_rooms_and_users`: verify `active_rooms` and `total_users` update while clients are connected and return to 0 after disconnect.
- `test_room_status_case_insensitive_and_nonexistent`: verify `/rooms/testroom` matches `TESTROOM` and returns `host_id`, `members_count`, `controller_holder`, `controller_queue`.
- `test_webrtc_signaling_targeted_and_broadcast`: verify `webrtc_offer` with `target_id` goes only to target (`send_to`), and `ice_candidate` without `target_id` broadcasts to others (`exclude=client_id`) with `sender_id` injected.
- `test_chat_message_broadcast_and_blank_ignored`: verify non-empty `chat_message` broadcasts with `sender_id`, `username`, `text`, `timestamp`; whitespace-only `chat_message` is ignored.
- `test_invalid_json_ignored`: verify sending malformed JSON does not crash or close the WebSocket.
- `test_controller_queue_deduplication_and_holder_guard`: verify `request_controller` ignores duplicate requests and ignores requests from the current `controller_holder`.
- `test_pass_controller_authorization_and_invalid_target`: verify non-host/non-holder cannot pass controller, and passing to an unknown `target_id` is ignored.
- `test_reclaim_controller_non_host_ignored`: verify non-host sending `reclaim_controller` does not change `controller_holder`.
- `test_holder_disconnect_returns_control_to_host`: verify when a non-host `controller_holder` disconnects, `room.controller_holder` resets to `room.host_id` and remaining members receive `room_state`.
- `test_broadcast_removes_dead_connection`: test `RoomSession.broadcast` and `RoomSession.send_to` error handling when `ws.send_text` raises an exception.

- [ ] **Step 2: Run signaling tests with coverage**

Run:
```bash
PYTHONPATH=signaling .venv/bin/pytest signaling/tests -v --cov=app --cov-report=term-missing
```
Expected: All signaling tests pass with ~100% coverage of `signaling/app/main.py`.

---

### Task 3: Expand `controller/` Test Suite Across Mock, Linux, and Windows Handlers

**Files:**
- Modify: `controller/tests/test_sidecar.py` (or add `controller/tests/test_controller.py`)
- Source: `controller/agent_mock.py`, `controller/agent_linux.py`, `controller/agent_win.py`

- [ ] **Step 1: Add tests for `agent_mock.py` WebSocket handler and edge cases**

- `test_deadzone_exact_boundary`: `apply_deadzone(0.08)` with `deadzone=0.08` returns `0.08` (since `<` is strict), `apply_deadzone(0.0799)` returns `0.0`.
- `test_process_frame_default_seq_and_empty_payload`: missing `seq` defaults to `total_packets`; empty payload works cleanly.
- `test_mock_websocket_handler_ping_reset_gamepad_and_invalid_json`: use `asyncio.run` with an async fake WebSocket yielding `invalid json`, `gamepad_state`, `reset` (assert `reset_ack`), and `ping` (assert `pong` with `packets_received == 1`).

- [ ] **Step 2: Add tests for `agent_linux.py` and `agent_win.py` with OS driver boundaries stubbed**

- `test_linux_handler_missing_evdev_raises_runtime_error`: verify `LinuxGamepadHandler()` raises `RuntimeError` when `evdev` is `None`.
- `test_linux_handler_process_frame_and_reset`: monkeypatch `evdev`/`UInput`/`ecodes` in `agent_linux`, test button press/release, D-pad `BTN_DPAD_*`, trigger scaling (`0.0..1.0` -> `0..255`), axis scaling (`-1.0..1.0` -> `-32768..32767` with deadzone), `syn()`, and `reset()`.
- `test_windows_handler_missing_vgamepad_raises_runtime_error`: verify `WindowsGamepadHandler()` raises `RuntimeError` when `vg` is `None`.
- `test_windows_handler_process_frame_and_reset`: monkeypatch `vg` and `BUTTON_MAP` in `agent_win`, test `press_button`/`release_button`, `left_trigger_float`/`right_trigger_float`, `left_joystick_float`/`right_joystick_float`, `update()`, and `reset()`.

- [ ] **Step 3: Run controller tests with coverage**

Run:
```bash
PYTHONPATH=controller .venv/bin/pytest controller/tests -v --cov=agent_mock --cov=agent_linux --cov=agent_win --cov-report=term-missing
```
Expected: All controller tests pass.

---

### Task 4: Add Comprehensive `database/` Test Suite

**Files:**
- Create: `database/tests/conftest.py`
- Create: `database/tests/test_database_and_users.py`
- Create: `database/tests/test_rooms_and_roles.py`
- Create: `database/tests/test_social_and_bans.py`
- Source: `database/database.py`, `database/models/*.py`, `database/repositories/*.py`

- [ ] **Step 1: Create `database/tests/conftest.py` with isolated in-memory SQLite fixture**

Create an in-memory SQLite engine (`sqlite:///:memory:`), attach the `PRAGMA foreign_keys=ON` listener, create all tables via `Base.metadata.create_all(bind=engine)`, and yield a `Session` that rolls back/closes after each test.

- [ ] **Step 2: Write tests for `database.py`, `UserRepo`, and `UserSettingsRepo` (`test_database_and_users.py`)**

Test:
- `init_db()` and `get_session()` against a temporary `tmp_path` SQLite file (monkeypatching `engine`/`Session` or verifying foreign keys `PRAGMA foreign_keys` is ON).
- `UserRepo`: `create_user` (auto-creates `UserSettings`), getters (`get_local_id`, `get_local_publicKey`, `get_local_passwordHash`, `get_local_firstName`, `get_local_lastName`), updates (`update_local_publicKey`, `update_local_passwordHash`, `update_local_firstName`, `update_local_lastName`), and `ValueError` when updating with no user in DB; `delete_local_user` (cascades to `UserSettings`).
- `UserSettingsRepo`: create, read, update (`push_to_talk`, `mute_mic`, `dark_mode`, etc.), and missing-record error handling.

- [ ] **Step 3: Write tests for `RoomRepo`, `RoomSettingsRepo`, `RoomMemberRepo`, `RolesRepo`, `PermissionsRepo`, `RolePermissionRepo` (`test_rooms_and_roles.py`)**

Test:
- `RoomRepo`: create room, get by code/ID, update, delete, nonexistent lookup.
- `RoomSettingsRepo`: create, get, update, nonexistent/error paths.
- `RoomMemberRepo`: add member to room with role, list/get members, update role, remove member, foreign-key enforcement when room/role/user does not exist (`IntegrityError`).
- `RolesRepo`, `PermissionsRepo`, `RolePermissionRepo`: create roles & permissions, assign permission to role, query role permissions, remove/delete, duplicate handling.

- [ ] **Step 4: Write tests for `FriendsListRepo`, `KnownPeerRepo`, `HostBanRepo` (`test_social_and_bans.py`)**

Test:
- `FriendsListRepo`: add friend, list friends, duplicate/self-friend or status updates, remove friend.
- `KnownPeerRepo`: add known peer, lookup, update last seen/trust, delete.
- `HostBanRepo`: ban user from room/host, check ban status, unban, duplicate ban or nonexistent unban handling.

- [ ] **Step 5: Run database tests with coverage**

Run:
```bash
PYTHONPATH=. .venv/bin/pytest database/tests -v --cov=database --cov-report=term-missing
```
Expected: All database tests pass; inspect any uncovered lines and add tests for them.

---

### Task 5: Add `client/` Vitest Unit & Component Tests

**Files:**
- Create: `client/vitest.config.ts`
- Create: `client/src/__tests__/setup.ts`
- Create: `client/src/__tests__/useSignaling.test.ts`
- Create: `client/src/__tests__/useGamepad.test.ts`
- Create: `client/src/__tests__/components.test.tsx`

- [ ] **Step 1: Configure Vitest (`client/vitest.config.ts` and `client/src/__tests__/setup.ts`)**

Configure `jsdom` environment, `@testing-library/jest-dom` setup, and clean mocks for `window.electronAPI` / `WebSocket` / `navigator.getGamepads` where browser APIs are absent in jsdom.

- [ ] **Step 2: Write tests for `useSignaling` and `useGamepad` hooks**

- `useSignaling.test.ts`: test WebSocket connection lifecycle, `room_state` updates, `chat_message` appending, `controller_queue_updated` / `controller_passed` / `controller_reclaimed` state transitions, and outbound `sendChat`, `requestController`, `passController`, `reclaimController`.
- `useGamepad.test.ts`: test polling `navigator.getGamepads()` when active controller holder, button/trigger/axis normalization, and cleanup on unmount / when not controller holder.

- [ ] **Step 3: Write component tests (`components.test.tsx`)**

Test rendering and interactions for `GamepadVisualizer`, `ChatPanel` (message display + submit), and `MemberQueueSidebar` (member list, host badge, request/pass/reclaim buttons).

- [ ] **Step 4: Run client tests and TypeScript build**

Run:
```bash
cd client && npm test && npm run build
```
Expected: All Vitest tests pass and `tsc && vite build` exits 0.

---

### Task 6: Update CI Workflow and Root Scripts

**Files:**
- Modify: `.github/workflows/ci.yml`
- Modify: `package.json`

- [ ] **Step 1: Update `.github/workflows/ci.yml`**

- Add `pip install -r database/requirements.txt` and `PYTHONPATH=. pytest database/tests -v` to `test-backend-and-sidecar` (and rename step/job labels from `Sidecar` to `Controller` where appropriate).
- Add `npm test` before `npm run build` in `build-client`.

- [ ] **Step 2: Update root `package.json`**

Fix `"test:signaling": "PYTHONPATH=signaling pytest signaling/tests -v"`, `"test:controller": "PYTHONPATH=controller pytest controller/tests -v"`, `"test:database": "PYTHONPATH=. pytest database/tests -v"`.

---

### Task 7: Update `README.md`, Existing `documentation/`, and Create `test-cases.md`

**Files:**
- Modify: `README.md`
- Modify: `documentation/tutorials/getting-started.md`
- Modify: `documentation/how-to/developer-workflows.md`
- Modify: `documentation/reference/architecture-and-specs.md`
- Create: `documentation/reference/test-cases.md`

- [ ] **Step 1: Update `README.md` for Rubric Section 7 (Install / Run / README)**

Ensure `README.md` clearly documents:
- Project overview & updated directory structure (`client/`, `signaling/`, `controller/`, `database/`, `infra/`, `documentation/`).
- Prerequisites & required software/dependencies (Python 3.11+, Node.js 20+, Docker & Docker Compose, OS-specific virtual controller drivers: ViGEmBus on Windows, `/dev/uinput` permissions on Linux).
- Configuration (environment variables/ports: signaling `8080`, Coturn `3478`, controller WebSocket `9876`, Vite dev server).
- Database setup (`database/requirements.txt`, SQLite `pass_the_controller.db`, `init_db()`).
- Build & run steps for all components (`infra`, `signaling`, `controller`, `client`).
- Running all automated tests (`signaling`, `controller`, `database`, `client`).
- Sample test data / room codes (e.g., room code `TESTROOM`, `player_1`/`Alice` host, `player_2`/`Bob` guest).
- Known limitations (e.g., `main` branch uses starter in-memory room state without persistent auth wired to `database/` yet; `agent_linux.py` requires `/dev/uinput` access; `agent_win.py` requires ViGEmBus; macOS uses `agent_mock.py`).
- Fix broken link to `Docs/Project Docs/Platform and Developer Experience Strategy.md`.

- [ ] **Step 2: Update stale `sidecar/` and missing `database/` references in `documentation/`**

Update `getting-started.md`, `developer-workflows.md`, and `architecture-and-specs.md` so all paths, commands, and test instructions match `controller/`, `database/`, and `client/`.

- [ ] **Step 3: Create `documentation/reference/test-cases.md` for Rubric Section 6 (Project Test Cases)**

Document major test cases across `signaling`, `controller`, `database`, and `client` in structured tables with:
- Test ID & Name
- Component & Category (`Normal`, `Boundary`, `Invalid/Error`, `Integration`)
- Objective / Input / Precondition
- Expected Result
- Actual Result / Status (from actual test runs)
- Defects & Fixes (e.g., CI `PYTHONPATH` `ModuleNotFoundError` fix, plus any defects discovered during Task 2–5).

- [ ] **Step 4: Apply `/humanizer` to all edited/created Markdown files**

Review `README.md`, `test-cases.md`, and updated `documentation/` files to remove AI-writing patterns (em dashes used as universal connectors, not-X-but-Y contrasts, inflated claims, forced triads, decorative bolding) while preserving all technical commands, paths, and data.

---

### Task 8: Final Verification Before Completion

- [ ] **Step 1: Run all Python and Client tests + coverage + build**

Run:
```bash
PYTHONPATH=signaling .venv/bin/pytest signaling/tests -v --cov=app --cov-report=term-missing
PYTHONPATH=controller .venv/bin/pytest controller/tests -v --cov=agent_mock --cov=agent_linux --cov=agent_win --cov-report=term-missing
PYTHONPATH=. .venv/bin/pytest database/tests -v --cov=database --cov-report=term-missing
cd client && npm test && npm run build
```
Expected: Zero failures, zero build errors, and `test-cases.md` actual results match the observed test counts.
