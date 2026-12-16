import { describe, it, expect, beforeEach, afterEach } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import { useSignaling } from '../renderer/hooks/useSignaling';

class MockWebSocket {
  static OPEN = 1;
  static instances: MockWebSocket[] = [];

  url: string;
  readyState = MockWebSocket.OPEN;
  sent: string[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;

  constructor(url: string) {
    this.url = url;
    MockWebSocket.instances.push(this);
  }

  send(data: string) {
    this.sent.push(data);
  }

  close() {
    this.onclose?.();
  }
}

describe('useSignaling', () => {
  const originalWebSocket = globalThis.WebSocket;

  beforeEach(() => {
    MockWebSocket.instances = [];
    (globalThis as unknown as { WebSocket: typeof MockWebSocket }).WebSocket = MockWebSocket;
  });

  afterEach(() => {
    globalThis.WebSocket = originalWebSocket;
  });

  it('connects, processes room/queue/chat events, and sends commands', () => {
    const { result, unmount } = renderHook(() =>
      useSignaling('ws://localhost:8080', 'ROOM1', 'p1', 'Alice', true)
    );

    expect(MockWebSocket.instances).toHaveLength(1);
    const ws = MockWebSocket.instances[0];
    expect(ws.url).toBe('ws://localhost:8080/ws/ROOM1/p1?username=Alice&is_host=true');

    act(() => {
      ws.onopen?.();
    });
    expect(result.current.connected).toBe(true);

    act(() => {
      ws.onmessage?.({
        data: JSON.stringify({
          type: 'room_state',
          room_code: 'ROOM1',
          host_id: 'p1',
          controller_holder: 'p1',
          controller_queue: [],
          members: [{ client_id: 'p1', username: 'Alice', is_host: true }],
        }),
      });
    });
    expect(result.current.roomState.roomCode).toBe('ROOM1');
    expect(result.current.roomState.members).toHaveLength(1);

    act(() => {
      ws.onmessage?.({
        data: JSON.stringify({
          type: 'controller_queue_updated',
          controller_holder: 'p1',
          controller_queue: ['p2'],
        }),
      });
      ws.onmessage?.({
        data: JSON.stringify({
          type: 'controller_passed',
          controller_holder: 'p2',
          controller_queue: [],
        }),
      });
      ws.onmessage?.({
        data: JSON.stringify({
          type: 'chat_message',
          sender_id: 'p2',
          username: 'Bob',
          text: 'Hello!',
          timestamp: 1234,
        }),
      });
    });

    expect(result.current.roomState.controllerHolder).toBe('p2');
    expect(result.current.messages).toHaveLength(1);
    expect(result.current.messages[0].text).toBe('Hello!');

    act(() => {
      result.current.sendChatMessage('Hi Bob');
      result.current.requestController();
      result.current.passController('p2');
      result.current.reclaimController();
    });

    expect(ws.sent.map((s) => JSON.parse(s))).toEqual([
      { type: 'chat_message', text: 'Hi Bob' },
      { type: 'request_controller' },
      { type: 'pass_controller', target_id: 'p2' },
      { type: 'reclaim_controller' },
    ]);

    act(() => {
      ws.onclose?.();
    });
    expect(result.current.connected).toBe(false);

    unmount();
  });

  it('skips connecting when roomCode or clientId is empty', () => {
    renderHook(() => useSignaling('ws://localhost:8080', '', 'p1', 'Alice', false));
    expect(MockWebSocket.instances).toHaveLength(0);
  });
});
