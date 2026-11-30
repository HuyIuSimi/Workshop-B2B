import {useEffect, useRef, useState} from 'react';
import {subscribe, subscribeStatus, type RealtimeEvent, type RealtimeStatus} from '../realtime';

const DEBOUNCE_MS = 300;

/**
 * Run `handler` (debounced) for realtime events accepted by `accept`.
 * The latest handler/accept are kept in refs so callers can pass inline closures.
 */
export function useRealtime(accept: (event: RealtimeEvent) => boolean, handler: () => void) {
  const acceptRef = useRef(accept);
  const handlerRef = useRef(handler);
  acceptRef.current = accept;
  handlerRef.current = handler;

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const unsubscribe = subscribe(event => {
      if (!acceptRef.current(event)) return;
      clearTimeout(timer);
      timer = setTimeout(() => handlerRef.current(), DEBOUNCE_MS);
    });
    return () => {
      clearTimeout(timer);
      unsubscribe();
    };
  }, []);
}

export function useRealtimeStatus() {
  const [status, setStatus] = useState<RealtimeStatus>('off');
  useEffect(() => subscribeStatus(setStatus), []);
  return status;
}
