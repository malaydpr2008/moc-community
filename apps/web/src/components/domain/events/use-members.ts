"use client";

import { apiFetch, type AdminMemberProfile } from "@moc-community/api-client";
import * as React from "react";

import { orOffline } from "@/lib/connection";
import type { EntryPerson } from "@/lib/entries";

export type SitePerson = EntryPerson & { full_name_hi?: string };

/**
 * Everybody who can be entered, and whether the list came. Only admins may ask for it, so whoever only helps with one
 * event gets "missing": say so, or the same person is made a second time.
 */
export function useSitePeople(wanted: boolean): { people: SitePerson[]; state: "loading" | "ready" | "missing" } {
  const [people, setPeople] = React.useState<SitePerson[]>([]);
  const [state, setState] = React.useState<"loading" | "ready" | "missing">("loading");
  React.useEffect(() => {
    if (!wanted) return;
    let here = true;
    // Not /members/: that is the directory, with only those who chose to be in it.
    void orOffline(apiFetch<AdminMemberProfile[]>("/api/v1/admin/members/", { cache: "no-store" })).then((r) => {
      if (!here) return;
      if (!r.ok || !r.data) return setState("missing");
      setPeople(
        r.data.map((m) => ({
          id: m.id,
          full_name: m.full_name,
          full_name_hi: m.full_name_hi ?? "",
          phone: m.phone ?? "",
          date_of_birth: m.date_of_birth ?? null,
          approx_age: m.approx_age ?? null,
          village_unit: m.village_unit ?? "",
          gender: m.gender ?? "",
          age_group: m.age_group ?? "",
        })),
      );
      setState("ready");
    });
    return () => {
      here = false;
    };
  }, [wanted]);
  return { people, state };
}

export const useMembers = (wanted: boolean): SitePerson[] => useSitePeople(wanted).people;
