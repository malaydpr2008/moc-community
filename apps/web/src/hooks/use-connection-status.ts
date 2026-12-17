"use client";

import * as React from "react";

export interface ConnectionStatusState {
  is_online: boolean;
  shell_cached: boolean;
  pending_count: number;
  last_checked_at: string | null;
}

export function useConnectionStatus() {
  const [status, setStatus] = React.useState<ConnectionStatusState>({
    is_online: true,
    shell_cached: false,
    pending_count: 0,
    last_checked_at: null,
  });

  const refresh = React.useCallback(() => {
    const isOnline = typeof navigator !== "undefined" ? navigator.onLine : true;
    const shellCached =
      typeof navigator !== "undefined" &&
      "serviceWorker" in navigator &&
      Boolean(navigator.serviceWorker.controller);

    setStatus((prev) => ({
      ...prev,
      is_online: isOnline,
      shell_cached: shellCached,
      pending_count: 0,
      last_checked_at: new Date().toISOString(),
    }));
  }, []);

  React.useEffect(() => {
    refresh();

    const handleOnline = () => {
      setStatus((prev) =>
        prev.is_online
          ? prev
          : { ...prev, is_online: true, last_checked_at: new Date().toISOString() },
      );
    };

    const handleOffline = () => {
      setStatus((prev) =>
        !prev.is_online
          ? prev
          : { ...prev, is_online: false, last_checked_at: new Date().toISOString() },
      );
    };

    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);

    const sw = typeof navigator !== "undefined" ? navigator.serviceWorker : undefined;
    sw?.addEventListener("controllerchange", refresh);

    return () => {
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
      sw?.removeEventListener("controllerchange", refresh);
    };
  }, [refresh]);

  return { status, refresh };
}
