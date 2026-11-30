import {useCallback, useEffect, useState} from 'react';

/** Minimal History API router: current pathname plus a navigate() helper. */
export function usePath() {
  const [path, setPath] = useState(location.pathname);

  useEffect(() => {
    const onPopState = () => setPath(location.pathname);
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  const navigate = useCallback((next: string) => {
    history.pushState({}, '', next);
    setPath(next);
  }, []);

  return [path, navigate] as const;
}
