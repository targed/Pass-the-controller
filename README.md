# Pass the Controller

Pass the Controller is a desktop social gaming platform that recreates local couch co-op over the internet. A host streams gameplay over WebRTC while friends join a room, chat, queue for turns, and send live controller inputs to a virtual gamepad daemon on the host machine.

## Repository Structure

```text
Pass-the-controller/
├── client/          # Electron + React 19 + TypeScript desktop app
├── signaling/       # FastAPI + WebSocket signaling and room state server
├── controller/      # Local Python virtual gamepad daemons (mock, Linux uinput, Windows ViGEmBus)
├── database/        # SQLite + SQLAlchemy 2.0 models and repositories
├── infra/           # Docker Compose setup for signaling and Coturn STUN/TURN
├── documentation/   # Diátaxis guides, architecture reference, and test case documentation
└── Docs/            # Capstone proposals, planning notes, and prototype images
```

## Required Software and Dependencies

- **Python 3.11+** for `signaling/`, `controller/`, and `database/`
- **Node.js 20+** and **npm** (or `pnpm`) for `client/`
- **Docker** and **Docker Compose** (optional, for containerized signaling and Coturn)
- **OS virtual controller drivers** (only needed for native input injection, not for mock mode or tests):
  - **Windows:** [ViGEmBus driver](https://github.com/nefarius/ViGEmBus/releases) and `vgamepad`
  - **Linux:** `python-evdev` and read/write access to `/dev/uinput` (`sudo usermod -aG input $USER` or a udev rule)
  - **macOS:** Use `controller/agent_mock.py` (macOS has no kernel virtual Xbox gamepad driver wired in this repo)

## Configuration

Default ports and endpoints used across the services:

- **Signaling HTTP & WebSocket server:** `http://localhost:8080` (`GET /health`, `GET /rooms/{room_code}`, `WS /ws/{room_code}/{client_id}`)
- **Coturn STUN/TURN server:** port `3478` (TCP and UDP), configured in [turnserver.conf](file:///home/targed/Documents/Git/Pass-the-controller/infra/coturn/turnserver.conf)
- **Controller WebSocket daemon:** `ws://127.0.0.1:9876` (override with `--host` and `--port`)
- **Local SQLite database:** `database/pass_the_controller.db` with `PRAGMA foreign_keys=ON` enabled on every connection

## Setup and Installation

### 1. Python Dependencies

Create a virtual environment and install the dependencies for whichever components you are running or testing:

```bash
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r signaling/requirements.txt
pip install -r controller/requirements.txt
pip install -r database/requirements.txt
```

### 2. Database Setup

Initialize the local SQLite schema (`database/pass_the_controller.db`):

```bash
PYTHONPATH=. python3 -c "from database.database import init_db; init_db()"
```

### 3. Client Dependencies

```bash
cd client
npm install
```

## Build and Run

### Option A: Docker Compose (Signaling + Coturn)

```bash
docker compose -f infra/docker-compose.yml up -d
```

Verify the signaling service is healthy:

```bash
curl http://localhost:8080/health
```

### Option B: Run Services Locally

Start the signaling server:

```bash
PYTHONPATH=signaling uvicorn app.main:app --host 0.0.0.0 --port 8080
```

Start the controller daemon (choose mock, Linux, or Windows):

```bash
python3 controller/agent_mock.py --port 9876
# Linux native:   python3 controller/agent_linux.py --port 9876
# Windows native: python controller/agent_win.py --port 9876
```

Launch the Electron + React client in development mode, or run a production typecheck and bundle:

```bash
cd client
npm run dev
# Production typecheck + Vite bundle:
npm run build
```

## Sample Data and Manual Smoke Test

To test a session without physical controllers or external accounts:

1. Start the signaling server (`localhost:8080`), `controller/agent_mock.py` (`127.0.0.1:9876`), and `client` (`npm run dev`).
2. Open two client windows (or connect via WebSocket) with sample values:
   - **Room code:** `TESTROOM` (room codes are normalized to uppercase)
   - **Host:** `client_id=player_1`, `username=Alice`, `is_host=true`
   - **Guest:** `client_id=player_2`, `username=Bob`, `is_host=false`
3. Sample `gamepad_state` packet accepted by `controller/agent_mock.py`:

```json
{
  "type": "gamepad_state",
  "seq": 101,
  "buttons": { "A": 1, "B": 0 },
  "triggers": { "LT": 0.5, "RT": 1.0 },
  "axes": { "left_x": 0.04, "left_y": -0.85, "right_x": 0.9, "right_y": 0.02 }
}
```

## Running Automated Tests

```bash
# Python tests (run from repo root)
PYTHONPATH=signaling pytest signaling/tests -v
PYTHONPATH=controller pytest controller/tests -v
PYTHONPATH=. pytest database/tests -v

# Client tests and TypeScript build
cd client && npm test && npm run build
```

For documented test objectives, inputs, expected/actual results, and defect history, see [test-cases.md](file:///home/targed/Documents/Git/Pass-the-controller/documentation/reference/test-cases.md).

## Known Limitations

- The signaling server on `main` stores active rooms in memory (`rooms` dictionary) and does not yet persist sessions or accounts to `database/pass_the_controller.db`.
- Native virtual gamepad injection requires OS-level drivers (`ViGEmBus` on Windows, `/dev/uinput` permissions on Linux). On macOS, only `agent_mock.py` is supported.
- The `client` Electron main process IPC and WebRTC media capture are typechecked by `tsc`, while automated Vitest coverage targets the React hooks (`useSignaling`, `useGamepad`) and UI components.

## Documentation

- [Getting Started Tutorial](file:///home/targed/Documents/Git/Pass-the-controller/documentation/tutorials/getting-started.md)
- [Developer Workflows and How-To Guides](file:///home/targed/Documents/Git/Pass-the-controller/documentation/how-to/developer-workflows.md)
- [Architecture and Protocol Reference](file:///home/targed/Documents/Git/Pass-the-controller/documentation/reference/architecture-and-specs.md)
- [Test Cases and Verification Report](file:///home/targed/Documents/Git/Pass-the-controller/documentation/reference/test-cases.md)
- [Project Status and Roadmap](file:///home/targed/Documents/Git/Pass-the-controller/documentation/explanation/project-status-and-roadmap.md)
- [Platform and Developer Experience Strategy](file:///home/targed/Documents/Git/Pass-the-controller/Docs/Project%20Docs/Platform%20and%20Developer%20Experience%20Strategy.md)

## The Capstone Team

- **Luke Kaiser:** DevOps, Infrastructure, Platform & DevX Lead
- **Lyla Graham:** Frontend Developer & UI/UX Lead
- **Simon Leeker:** Networking & Distributed Protocols Lead
- **Michael Allen:** Product Owner & Backend/Signaling Lead
- **Sam Hajdukiewicz:** System Architect & Host Input Engine Lead
- **Joshua Dobbs:** QA, Testing & Multi-OS Client Lead
