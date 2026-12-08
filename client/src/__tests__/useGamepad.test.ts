import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook } from '@testing-library/react';
import { useGamepad } from '../renderer/hooks/useGamepad';

describe('useGamepad', () => {
  const originalRaf = globalThis.requestAnimationFrame;
  const originalCancelRaf = globalThis.cancelAnimationFrame;

  beforeEach(() => {
    vi.spyOn(globalThis, 'cancelAnimationFrame').mockImplementation(() => {});
  });

  afterEach(() => {
    globalThis.requestAnimationFrame = originalRaf;
    globalThis.cancelAnimationFrame = originalCancelRaf;
    vi.restoreAllMocks();
  });

  it('reads connected gamepad buttons, triggers, and inverted Y axes', () => {
    const onFrame = vi.fn();
    const fakeButtons = Array.from({ length: 17 }, (_, idx) => ({
      pressed: idx === 0,
      value: idx === 6 ? 0.25 : idx === 7 ? 0.9 : idx === 0 ? 1 : 0,
    }));

    Object.defineProperty(navigator, 'getGamepads', {
      configurable: true,
      value: () => [
        {
          connected: true,
          id: 'Xbox 360 Controller',
          buttons: fakeButtons,
          axes: [0.5, -0.75, -0.25, 0.5],
        },
      ],
    });

    let ranOnce = false;
    globalThis.requestAnimationFrame = ((cb: FrameRequestCallback) => {
      if (!ranOnce) {
        ranOnce = true;
        cb(0);
      }
      return 1;
    }) as typeof requestAnimationFrame;

    const { result, unmount } = renderHook(() => useGamepad(onFrame));

    expect(result.current.connected).toBe(true);
    expect(result.current.id).toBe('Xbox 360 Controller');
    expect(result.current.buttons.A).toBe(1);
    expect(result.current.triggers).toEqual({ LT: 0.25, RT: 0.9 });
    expect(result.current.axes).toEqual({
      left_x: 0.5,
      left_y: 0.75,
      right_x: -0.25,
      right_y: -0.5,
    });
    expect(onFrame).toHaveBeenCalledTimes(1);

    unmount();
    expect(globalThis.cancelAnimationFrame).toHaveBeenCalledWith(1);
  });

  it('defaults to disconnected when no gamepad is present', () => {
    Object.defineProperty(navigator, 'getGamepads', {
      configurable: true,
      value: () => [],
    });

    let ranOnce = false;
    globalThis.requestAnimationFrame = ((cb: FrameRequestCallback) => {
      if (!ranOnce) {
        ranOnce = true;
        cb(0);
      }
      return 2;
    }) as typeof requestAnimationFrame;

    const { result } = renderHook(() => useGamepad());
    expect(result.current.connected).toBe(false);
    expect(result.current.id).toBe('No Gamepad Detected');
  });
});
