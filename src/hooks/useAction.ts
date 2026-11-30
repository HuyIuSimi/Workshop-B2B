import {useState} from 'react';
import {errorMessage} from '../constants';

/**
 * Tracks a busy flag for an async action and reports failures through a
 * (possibly shared) error setter. Clears the error before each run.
 */
export function useAction(setError: (text: string) => void, initialBusy = false) {
  const [busy, setBusy] = useState(initialBusy);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError('');
    try {
      await action();
    } catch (error) {
      setError(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return [busy, run] as const;
}
