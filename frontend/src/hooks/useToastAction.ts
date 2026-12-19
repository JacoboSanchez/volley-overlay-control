import { useCallback, useRef, useState } from 'react';
import { useToast } from '../components/Toast';
import {
  apiErrorMessage,
  formatApiError,
  useAsyncAction,
  type UseAsyncActionResult,
} from './useAsyncAction';

/**
 * {@link useAsyncAction} for the account pages' dominant shape: a single
 * action whose failure is announced with an error toast rather than an inline
 * banner, showing the API's own `detail` when there is one and `fallback`
 * otherwise.
 *
 * `pending` still drives the button's disabled/spinner state; `error` is
 * available for callers that also want the message inline.
 */
export function useToastAction<T extends unknown[]>(
  fn: (...args: T) => Promise<void>,
  fallback: string,
): UseAsyncActionResult<T> {
  const { toast } = useToast();
  return useAsyncAction(fn, {
    formatError: formatApiError(fallback),
    onError: (message) => toast(message, 'error'),
  });
}

export interface ToastRunner {
  /**
   * Run `fn` unless another run is still in flight; resolves to whether it
   * went through. A failure is announced with an error toast: the API's own
   * `detail` when there is one, the runner's `fallback` otherwise.
   */
  run: (fn: () => Promise<void>) => Promise<boolean>;
  pending: boolean;
}

/**
 * One in-flight guard shared by a screen's whole set of actions, with failures
 * announced as toasts — the toast twin of `useAsyncRunner`.
 *
 * The guard is what blocks a second action, so the screen's controls can stay
 * focusable (`aria-disabled`) while one runs instead of being `disabled`,
 * which would drop keyboard focus to the top of the page.
 */
export function useToastRunner(fallback: string): ToastRunner {
  const { toast } = useToast();
  const [pending, setPending] = useState(false);
  // A ref, not `pending`: two clicks in the same tick see the same render.
  const running = useRef(false);

  const run = useCallback(
    async (fn: () => Promise<void>) => {
      if (running.current) return false;
      running.current = true;
      setPending(true);
      try {
        await fn();
        return true;
      } catch (e) {
        toast(apiErrorMessage(e, fallback), 'error');
        return false;
      } finally {
        running.current = false;
        setPending(false);
      }
    },
    [toast, fallback],
  );

  return { run, pending };
}
