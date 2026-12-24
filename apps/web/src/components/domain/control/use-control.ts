"use client";

import type { ControlBoard, ControlKind, ControlMatches } from "@moc-community/api-client";
import * as React from "react";

import { troubleOf, type Trouble } from "@/components/domain/news/bits";
import { useSync } from "@/components/domain/sync-provider";
import { orOffline } from "@/lib/connection";
import { matchesWithWaiting, type ShownMatch } from "@/lib/control-matches";
import { withWaiting, type ShownBoard, type WaitingTap } from "@/lib/control";
import { fetchControl, fetchControlMatches } from "@/lib/events/control-api";
import { localDb, type LocalOutboxItem } from "@/lib/offline/db";
import { enqueueControlAction, generateUuidV4 } from "@/lib/offline/sync-client";

const AGAIN_MS = 15_000;

export interface Target {
  match_id?: string;
  performance_id?: string;
  category_id?: string;
  module_id?: string;
}

export interface Refusal {
  id: string;
  /** The tap it belongs to. */
  tap: string;
  code: string;
  what: string;
}

export interface Control {
  slug: string;
  board: ShownBoard | null;
  /** All matches of the event, once a page asked for them. */
  matches: (Pick<ControlMatches, "games"> & { matches: ShownMatch[] }) | null;
  problem: Trouble | null;
  /** The time of what is on the screen, while there is nothing newer. */
  copyOf: string | null;
  /** The time by the server's clock, also when the phone's clock is wrong. */
  now: number;
  /** Sends the tap at once; if the server does not take it, it is in `refused`. Gives its id, for Undo. */
  act: (kind: ControlKind, target: Target, data: Record<string, unknown>, what: string) => Promise<string>;
  undo: (id: string, what: string) => Promise<void>;
  isWaiting: (id: string) => boolean;
  refused: Refusal[];
  dismiss: (id: string) => Promise<void>;
  reload: () => Promise<void>;
}

const isTap = (i: LocalOutboxItem) => i.entity_type === "ControlAction";
const isOpen = (i: LocalOutboxItem) => i.status === "QUEUED" || i.status === "RETRYING";

/** Sends what waits. A sync that already runs may have started before this tap, so look again. */
export function useSendTaps(): () => Promise<void> {
  const { syncNow, refreshLocalState } = useSync();
  return React.useCallback(async () => {
    await refreshLocalState();
    for (let i = 0; i < 2; i += 1) {
      await syncNow().catch(() => {});
      const open = await localDb.sync_outbox.where("entity_type").equals("ControlAction").filter(isOpen).count();
      if (!open) break;
    }
  }, [refreshLocalState, syncNow]);
}

export function useControl(slug: string, ready: boolean, allMatches = false): Control {
  const { outboxItems, dismissRejected } = useSync();
  const send = useSendTaps();
  const [base, setBase] = React.useState<{ board: ControlBoard; ahead: number } | null>(null);
  const [problem, setProblem] = React.useState<Trouble | null>(null);
  const [copyOf, setCopyOf] = React.useState<string | null>(null);
  const [tick, setTick] = React.useState(() => Date.now());
  // Sent already, but not yet in the board that is shown: otherwise a tap would jump back for a moment.
  const [mine, setMine] = React.useState<WaitingTap[]>([]);
  const [list, setList] = React.useState<ControlMatches | null>(null);
  const shownAt = React.useRef<string | null>(null);

  const reload = React.useCallback(async () => {
    const waited = new Set((await localDb.sync_outbox.where("entity_type").equals("ControlAction").toArray()).map((i) => i.mutation_id));
    const asked = Date.now();
    // Together, so that a tap is never missing in one of the two for a moment.
    const [res, all] = await Promise.all([orOffline(fetchControl(slug)), allMatches ? orOffline(fetchControlMatches(slug)) : null]);
    if (all?.ok && all.data) {
      setList(all.data);
    }
    if (res.ok && res.data) {
      const board = res.data;
      setBase({ board, ahead: Date.parse(board.server_now) - asked });
      setProblem(null);
      setCopyOf(null);
      setMine((old) => old.filter((x) => waited.has(x.mutation_id) || Date.parse(x.created_at) > asked));
      shownAt.current = board.server_now;
      return;
    }
    const trouble = troubleOf(res.status);
    setProblem(trouble);
    if (trouble === "denied") {
      setBase(null);
      setList(null);
      shownAt.current = null;
      return;
    }
    // What is on the screen stays there, with its time. Nothing is kept on the phone (ADR 0022).
    setCopyOf(shownAt.current);
  }, [slug, allMatches]);

  React.useEffect(() => {
    if (!ready) return;
    void reload();
    const timer = setInterval(() => {
      setTick(Date.now());
      if (document.visibilityState === "visible") void reload();
    }, AGAIN_MS);
    const again = () => {
      if (document.visibilityState === "visible") void reload();
    };
    document.addEventListener("visibilitychange", again);
    window.addEventListener("online", again);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", again);
      window.removeEventListener("online", again);
    };
  }, [ready, reload]);

  const taps = React.useMemo(() => {
    const open: WaitingTap[] = outboxItems.filter((i) => isTap(i) && isOpen(i));
    const ids = new Set(open.map((i) => i.mutation_id));
    const refusedIds = new Set(outboxItems.filter((i) => i.status === "REJECTED").map((i) => i.mutation_id));
    return [...open, ...mine.filter((i) => !ids.has(i.mutation_id) && !refusedIds.has(i.mutation_id))];
  }, [outboxItems, mine]);

  const board = React.useMemo(() => (base ? withWaiting(base.board, taps) : null), [base, taps]);
  const matches = React.useMemo(
    () => (list ? { games: list.games, matches: matchesWithWaiting(list.matches, taps) } : null),
    [list, taps],
  );
  const festivalId = base?.board.festival_id;

  const queue = React.useCallback(
    async (entityId: string, payload: Record<string, unknown>, what: string) => {
      const item = await enqueueControlAction({ entityId, payload, summary: what });
      setMine((old) => [...old, item]);
      setTick(Date.now());
      // The page goes on while it is sent.
      void send().then(reload);
    },
    [send, reload],
  );

  const act: Control["act"] = React.useCallback(
    async (kind, target, data, what) => {
      const id = generateUuidV4();
      await queue(id, { festival_id: festivalId, kind, ...target, data, made_at: new Date().toISOString() }, what);
      return id;
    },
    [queue, festivalId],
  );

  const undo: Control["undo"] = React.useCallback((id, what) => queue(id, { undone: true }, what), [queue]);

  const refused = React.useMemo(
    () =>
      outboxItems
        .filter((i) => isTap(i) && i.status === "REJECTED")
        .map((i) => ({ id: i.mutation_id, tap: i.entity_id, code: (i.error_message ?? "").trim(), what: i.summary })),
    [outboxItems],
  );

  return {
    slug,
    board,
    matches,
    problem,
    copyOf,
    now: tick + (base?.ahead ?? 0),
    act,
    undo,
    isWaiting: (id) => outboxItems.some((i) => isTap(i) && isOpen(i) && i.entity_id === id),
    refused,
    dismiss: dismissRejected,
    reload,
  };
}
