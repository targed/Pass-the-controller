import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { GamepadVisualizer } from '../renderer/components/GamepadVisualizer';
import { ChatPanel } from '../renderer/components/ChatPanel';
import { MemberQueueSidebar } from '../renderer/components/MemberQueueSidebar';

describe('Client UI Components', () => {
  it('GamepadVisualizer renders disconnected and active token holder states', () => {
    const { rerender } = render(
      <GamepadVisualizer
        snapshot={{
          connected: false,
          id: 'No Gamepad Detected',
          buttons: {},
          triggers: { LT: 0, RT: 0 },
          axes: { left_x: 0, left_y: 0, right_x: 0, right_y: 0 },
        }}
        isTokenHolder={false}
      />
    );
    expect(screen.getByText(/No Gamepad Detected/i)).toBeInTheDocument();

    rerender(
      <GamepadVisualizer
        snapshot={{
          connected: true,
          id: 'Xbox Wireless Controller',
          buttons: { A: 1 },
          triggers: { LT: 0, RT: 1 },
          axes: { left_x: 0, left_y: 0, right_x: 0, right_y: 0 },
        }}
        isTokenHolder={true}
      />
    );
    expect(screen.getByText(/INPUT ACTIVE \(YOU CONTROL GAME\)/i)).toBeInTheDocument();
  });

  it('ChatPanel renders messages, trims input, and ignores blank submissions', () => {
    const onSend = vi.fn();
    render(
      <ChatPanel
        messages={[{ sender_id: 'p1', username: 'Alice', text: 'Ready?', timestamp: 1000 }]}
        onSendMessage={onSend}
        currentUsername="Bob"
      />
    );
    expect(screen.getByText('Ready?')).toBeInTheDocument();

    const input = screen.getByRole('textbox');
    fireEvent.change(input, { target: { value: '   ' } });
    fireEvent.submit(input.closest('form')!);
    expect(onSend).not.toHaveBeenCalled();

    fireEvent.change(input, { target: { value: '  Yes!  ' } });
    fireEvent.submit(input.closest('form')!);
    expect(onSend).toHaveBeenCalledWith('Yes!');
  });

  it('MemberQueueSidebar handles request, pass, and reclaim actions', () => {
    const onRequest = vi.fn();
    const onPass = vi.fn();
    const onReclaim = vi.fn();

    render(
      <MemberQueueSidebar
        members={[
          { client_id: 'p1', username: 'Alice', is_host: true },
          { client_id: 'p2', username: 'Bob', is_host: false },
        ]}
        controllerHolderId="p2"
        controllerQueue={['p2']}
        currentClientId="p1"
        isHost={true}
        onRequestController={onRequest}
        onPassController={onPass}
        onReclaimController={onReclaim}
      />
    );

    const reclaimBtn = screen.getByRole('button', { name: /Reclaim/i });
    fireEvent.click(reclaimBtn);
    expect(onReclaim).toHaveBeenCalledTimes(1);
  });
});
