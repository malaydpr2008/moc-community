"use client";

import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { useFollows } from "@/components/domain/live/use-follows";
import type { SheetPerson } from "@/lib/events/participant-people";
import { getMeta, setMeta } from "@/lib/offline/sync-client";

/** The entries of the visitor in this event, also without internet once the phone has seen them. */
export function useOwnEntries(slug: string, people: readonly SheetPerson[]) {
  const { session } = useAuth();
  const { own } = useFollows(slug);
  const key = session.authenticated && session.profile ? `own_entries:${session.profile.id}:${slug}` : "";
  const [kept, setKept] = React.useState<string[]>([]);

  const fresh = React.useMemo(
    () => [...new Set([...own, ...people.filter((p) => p.isMe).flatMap((p) => p.entries.map((e) => e.registrationId))])].sort(),
    [own, people],
  );

  React.useEffect(() => {
    let active = true;
    if (!key) setKept([]);
    else void getMeta<string[]>(key, []).then((ids) => active && setKept(ids));
    return () => {
      active = false;
    };
  }, [key]);

  React.useEffect(() => {
    if (key && fresh.length) void setMeta(key, fresh);
  }, [key, fresh]);

  const ids = React.useMemo(() => new Set(key ? (fresh.length ? fresh : kept) : []), [key, fresh, kept]);
  return { ids, signedIn: Boolean(key) };
}
