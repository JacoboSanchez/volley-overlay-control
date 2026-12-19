import { describe, it, expect, vi } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import type { ReactNode } from 'react';
import { ToastProvider } from '../components/Toast';
import { useToastAction, useToastRunner } from '../hooks/useToastAction';
import { ApiError } from '../api/http';

function wrapper({ children }: { children: ReactNode }) {
  return <ToastProvider>{children}</ToastProvider>;
}

describe('useToastAction', () => {
  it('does not toast on success', async () => {
    const { result } = renderHook(() => useToastAction(async () => {}, 'could not save'), {
      wrapper,
    });
    await act(async () => {
      await result.current.run();
    });
    expect(document.querySelector('.acc-toast')).toBeNull();
    expect(result.current.error).toBeNull();
  });

  it('toasts the API detail as an error', async () => {
    const { result } = renderHook(
      () =>
        useToastAction(async () => {
          throw new ApiError(409, 'raw envelope', 'name already taken');
        }, 'could not save'),
      { wrapper },
    );
    await act(async () => {
      await result.current.run();
    });
    const toastEl = document.querySelector('.acc-toast');
    expect(toastEl).not.toBeNull();
    expect(toastEl).toHaveClass('error');
    expect(toastEl?.textContent).toBe('name already taken');
  });

  it('toasts the fallback for a non-API failure', async () => {
    const { result } = renderHook(
      () =>
        useToastAction(async () => {
          throw new Error('socket hang up');
        }, 'could not save'),
      { wrapper },
    );
    await act(async () => {
      await result.current.run();
    });
    expect(document.querySelector('.acc-toast')?.textContent).toBe('could not save');
  });

  it('tracks pending across the run', async () => {
    let resolve!: () => void;
    const promise = new Promise<void>((res) => {
      resolve = res;
    });
    const { result } = renderHook(() => useToastAction(() => promise, 'could not save'), {
      wrapper,
    });
    let runPromise: Promise<void>;
    act(() => {
      runPromise = result.current.run();
    });
    expect(result.current.pending).toBe(true);
    await act(async () => {
      resolve();
      await runPromise;
    });
    expect(result.current.pending).toBe(false);
  });

  it('forwards call arguments to the wrapped function', async () => {
    const fn = vi.fn(async (_id: number) => {});
    const { result } = renderHook(() => useToastAction(fn, 'could not save'), { wrapper });
    await act(async () => {
      await result.current.run(7);
    });
    expect(fn).toHaveBeenCalledWith(7);
  });
});

describe('useToastRunner', () => {
  it('reports success, and toasts the API detail or the fallback on failure', async () => {
    const { result } = renderHook(() => useToastRunner('could not save'), { wrapper });
    let ok: boolean | undefined;
    await act(async () => {
      ok = await result.current.run(async () => {});
    });
    expect(ok).toBe(true);
    expect(document.querySelector('.acc-toast')).toBeNull();

    await act(async () => {
      ok = await result.current.run(async () => {
        throw new ApiError(400, 'raw envelope', 'phase names must be different');
      });
    });
    expect(ok).toBe(false);
    expect(document.body.textContent).toContain('phase names must be different');

    await act(async () => {
      await result.current.run(async () => {
        throw new Error('boom');
      });
    });
    expect(document.body.textContent).toContain('could not save');
    expect(result.current.pending).toBe(false);
  });

  it('refuses a second run while one is in flight, even from the same render', async () => {
    const { result } = renderHook(() => useToastRunner('could not save'), { wrapper });
    // One `run` for both calls: what two handlers of the same render hold.
    const { run } = result.current;
    let release = () => {};
    const second = vi.fn(async () => {});
    let outcomes: boolean[] = [];
    await act(async () => {
      const first = run(() => new Promise<void>((resolve) => (release = resolve)));
      const blocked = run(second);
      release();
      outcomes = await Promise.all([first, blocked]);
    });
    expect(outcomes).toEqual([true, false]);
    expect(second).not.toHaveBeenCalled();

    // Free again once the first one settled.
    await act(async () => {
      await run(second);
    });
    expect(second).toHaveBeenCalledTimes(1);
  });
});
