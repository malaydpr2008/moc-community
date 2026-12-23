"use client";

import type { FoundPerson } from "@moc-community/api-client";
import * as React from "react";

import { orOffline } from "@/lib/connection";
import { findPeopleFor } from "@/lib/events/control-api";

/** People by name or village while somebody types. Only names and villages come back. */
export function usePeople(slug: string, page: "control" | "event-admins", text: string) {
  const [people, setPeople] = React.useState<FoundPerson[]>([]);
  const [searching, setSearching] = React.useState(false);
  const [offline, setOffline] = React.useState(false);
  const wanted = text.trim();
  React.useEffect(() => {
    setPeople([]);
    if (wanted.length < 2) {
      setSearching(false);
      return;
    }
    let active = true;
    setSearching(true);
    const timer = setTimeout(() => {
      void orOffline(findPeopleFor(slug, page, wanted)).then((res) => {
        if (!active) return;
        setPeople(res.ok && res.data ? res.data : []);
        setOffline(res.status === 0);
        setSearching(false);
      });
    }, 300);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [slug, page, wanted]);
  return { people, searching, offline };
}
