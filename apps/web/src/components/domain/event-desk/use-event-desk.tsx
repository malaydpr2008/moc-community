"use client";

import {
  apiFetch,
  type ActivityModule,
  type EventCategory,
  type EventDashboard,
  type FestivalDetail,
  type TalentNominationListResponse,
} from "@moc-community/api-client";
import * as React from "react";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { useWorksHere } from "@/components/domain/control/staff-bar";
import { useSync } from "@/components/domain/sync-provider";
import { orOffline } from "@/lib/connection";
import type { DrawnGroup } from "@/lib/event-desk";
import { fetchEventDashboard, fetchFestivalDetail } from "@/lib/events/api";
import { fetchFestivalRequests, fetchVerificationSummary } from "@/lib/events/intake-api";
import { fetchNewsDesk } from "@/lib/events/news-api";
import { fetchFestivalEditSuggestions, fetchFestivalIdentityClaims } from "@/lib/events/sheet-api";
import { fetchVolunteers } from "@/lib/events/volunteer-api";
import { localDb } from "@/lib/offline/db";
import { getMeta } from "@/lib/offline/sync-client";
import { isMemberStaff, manageScope, onlyScoresMatches } from "@/lib/roles";

type Counts = { pending: number; approved: number; rejected: number };

export interface DeskSaid {
  text: string;
  bad: boolean;
}

/** What every page of one event in the workspace knows, loaded once by the frame around them (spec 039). */
export interface EventDesk {
  slug: string;
  /** Undefined while it loads, null when there is no such event or this person may not see it. */
  festival: FestivalDetail | null | undefined;
  /** For organizers, with internet. */
  board: EventDashboard | null;
  reload: () => Promise<void>;
  waiting: { entries: number; edits: number; claims: number; nominations: number; all: number };
  unpaired: number;
  /** Volunteers and news that wait; null: not for this person. */
  volunteers: number | null;
  news: number | null;
  /** `results`: more than the single matches somebody scores. The server decides again by itself. */
  may: { manage: boolean; review: boolean; own: boolean; control: boolean; results: boolean };
  setWaitingEntries: (n: number) => void;
  onEditCounts: (c: Counts) => void;
  onClaimCounts: (c: Counts) => void;
  onNominationCounts: (c: { pending: number }) => void;
  refreshEdits: () => Promise<void>;
  refreshOthers: () => Promise<void>;
  /** The groups with what they still need; without the server, as far as this phone knows. */
  groups: DeskGroupRow[];
  /** What was done last, or what did not work. */
  said: DeskSaid | null;
  say: (message: string | null, error?: string | null) => void;
  /** Saves, says what happened and loads again: what the old forms call. */
  changed: (message: string | null, error?: string | null) => Promise<void>;
  /** A name somebody looks for. It stays out of the address: addresses are kept in logs. */
  find: string;
  setFind: (text: string) => void;
}

export type DeskGroupRow = DrawnGroup & {
  name: string;
  name_hi: string;
  module_name: string;
  module_name_hi: string;
  module_slug: string;
  stage: boolean;
};

const DRAWN = new Set(["KNOCKOUT", "ROUND_ROBIN", "GROUPS_KNOCKOUT"]);

/** Runs on a stage with an order. A fun game never does: it only gets its places. */
export const isStageGame = (game: { kind?: string; template_type?: string }): boolean =>
  game.kind !== "FUN" && (game.template_type === "JUDGE_RUBRIC" || game.template_type === "PARTICIPATION");

function groupsOf(festival: FestivalDetail): DeskGroupRow[] {
  return festival.modules.flatMap((m) =>
    m.categories.map((c) => {
      const stage = isStageGame(m);
      const count = c as EventCategory & { performances_count?: number };
      return {
        id: c.id,
        name: c.name ?? "",
        name_hi: c.name_hi ?? "",
        module_name: m.name ?? "",
        module_name_hi: m.name_hi ?? "",
        module_slug: m.slug ?? "",
        entries: c.registrations_count ?? 0,
        stage,
        needs_draw: stage || DRAWN.has(c.format ?? ""),
        drawn: stage ? (count.performances_count ?? 0) > 0 : (c.matches_count ?? 0) > 0,
      };
    }),
  );
}

const Context = React.createContext<EventDesk | null>(null);

export function useEventDesk(): EventDesk {
  const desk = React.useContext(Context);
  if (!desk) throw new Error("useEventDesk needs the frame of the event page");
  return desk;
}

export function EventDeskProvider({ slug, children }: { slug: string; children: React.ReactNode }) {
  const { isOnline } = useSync();
  const { session } = useAuth();
  const [festival, setFestival] = useState<FestivalDetail | null | undefined>(undefined);
  const [board, setBoard] = useState<EventDashboard | null>(null);
  const [waitingCount, setWaitingCount] = useState(0);
  const [pendingEditsCount, setPendingEditsCount] = useState(0);
  const [pendingClaimsCount, setPendingClaimsCount] = useState(0);
  const [pendingNominationsCount, setPendingNominationsCount] = useState(0);
  const [unpairedCount, setUnpairedCount] = useState(0);
  const [volunteers, setVolunteers] = useState<number | null>(null);
  const [news, setNews] = useState<number | null>(null);
  const [said, setSaid] = useState<DeskSaid | null>(null);
  const [find, setFind] = useState("");

  const cacheFestivalLocal = useCallback(async (detail: FestivalDetail) => {
    try {
      const pending = await localDb.sync_outbox
        .where("status")
        .anyOf("QUEUED", "RETRYING")
        .toArray();
      const pendingFestFields = new Set<string>();
      const pendingModFields = new Map<string, Set<string>>();
      for (const item of pending) {
        if (item.entity_type === "Festival" && item.entity_id === detail.id) {
          for (const key of Object.keys(item.payload)) pendingFestFields.add(key);
        } else if (item.entity_type === "ActivityModule") {
          const set = pendingModFields.get(item.entity_id) ?? new Set<string>();
          for (const key of Object.keys(item.payload)) set.add(key);
          pendingModFields.set(item.entity_id, set);
        }
      }
      const existingFest = await localDb.festivals.get(detail.id);
      const nextFest = {
        id: detail.id,
        slug: detail.slug ?? slug,
        title: detail.title ?? "",
        title_hi: detail.title_hi,
        description: detail.description,
        description_hi: detail.description_hi,
        start_date: detail.start_date ?? null,
        end_date: detail.end_date ?? null,
        venue: detail.venue,
        venue_hi: detail.venue_hi,
        is_published: Boolean(detail.is_published),
        is_casual_bucket: detail.is_casual_bucket,
        is_practice: detail.is_practice,
        is_current: detail.is_current,
        short_name: detail.short_name,
        short_name_hi: detail.short_name_hi,
        cover_url: detail.cover_url,
        status: detail.status ?? "DRAFT",
        who_can_join: detail.who_can_join,
        public_intake_open: Boolean(detail.public_intake_open),
        max_sports_per_person: detail.max_sports_per_person ?? null,
        max_cultural_per_person: detail.max_cultural_per_person ?? null,
        max_total_per_person: detail.max_total_per_person ?? null,
        entries_open_at: detail.entries_open_at ?? null,
        entries_close_at: detail.entries_close_at ?? null,
        lists_locked: detail.lists_locked,
        event_type: detail.event_type,
        modules_count: detail.modules_count,
        version: detail.version,
        updated_at: detail.updated_at,
      };
      if (existingFest && pendingFestFields.size > 0) {
        const merged = { ...nextFest } as Record<string, unknown>;
        const prevRec = existingFest as unknown as Record<string, unknown>;
        for (const field of pendingFestFields) {
          if (field in prevRec) merged[field] = prevRec[field];
        }
        await localDb.festivals.put(merged as typeof nextFest);
      } else {
        await localDb.festivals.put(nextFest);
      }
      for (const mod of detail.modules) {
        const modWithVer = mod as ActivityModule & { version?: number };
        const existingMod = await localDb.modules.get(mod.id);
        const modRec = {
          id: mod.id,
          festival_id: mod.festival_id,
          name: mod.name ?? "",
          name_hi: mod.name_hi,
          slug: mod.slug ?? "",
          kind: mod.kind ?? "",
          entry_kind: mod.entry_kind ?? existingMod?.entry_kind,
          template_type: mod.template_type ?? "",
          template_config:
            mod.template_config && typeof mod.template_config === "object"
              ? (mod.template_config as Record<string, unknown>)
              : {},
          rules_summary: mod.rules_summary,
          rules_summary_hi: mod.rules_summary_hi,
          display_order: mod.display_order,
          live_status: mod.live_status,
          live_started_at: mod.live_started_at,
          live_ended_at: mod.live_ended_at,
          categories_count: mod.categories_count,
          open_categories_count: mod.open_categories_count,
          only_open_category: mod.only_open_category,
          registrations_count: mod.registrations_count,
          version: modWithVer.version ?? existingMod?.version ?? 0,
          updated_at: new Date().toISOString(),
        };
        const protectedMod = pendingModFields.get(mod.id);
        if (existingMod && protectedMod && protectedMod.size > 0) {
          const merged = { ...modRec } as Record<string, unknown>;
          const prevRec = existingMod as unknown as Record<string, unknown>;
          for (const field of protectedMod) {
            if (field in prevRec) merged[field] = prevRec[field];
          }
          await localDb.modules.put(merged as typeof modRec);
        } else {
          await localDb.modules.put(modRec);
        }
      }
    } catch {
      // Ignore cache write errors.
    }
  }, [slug]);

  const applyLocalFestivalFallback = useCallback(async () => {
    try {
      const localFest = await localDb.festivals.where("slug").equals(slug).first();
      const localMods = localFest
        ? await localDb.modules.where("festival_id").equals(localFest.id).toArray()
        : [];
      const localModById = new Map(localMods.map((m) => [m.id, m]));
      const groupsOf = new Map<string, EventCategory[]>();
      if (localFest) {
        const localReqs = await localDb.registration_requests
          .where("festival_id")
          .equals(localFest.id)
          .toArray();
        if (localReqs.length > 0) {
          setWaitingCount(localReqs.filter((r) => r.status === "WAITING").length);
        }
        if (localMods.length > 0) {
          const localCats = await localDb.categories
            .where("module_id")
            .anyOf(localMods.map((m) => m.id))
            .toArray();
          if (localCats.length > 0) {
            const localMatches = await localDb.matches.where("category_id").anyOf(localCats.map((c) => c.id)).toArray();
            for (const c of localCats) {
              const group = { ...c, matches_count: localMatches.filter((m) => m.category_id === c.id).length };
              groupsOf.set(c.module_id, [...(groupsOf.get(c.module_id) ?? []), group as unknown as EventCategory]);
            }
            const localRegs = await localDb.registrations
              .where("category_id")
              .anyOf(localCats.map((c) => c.id))
              .toArray();
            setUnpairedCount(
              localRegs.filter(
                (r) =>
                  Boolean(r.needs_partner) &&
                  (r.status === "REGISTERED" || r.status === "CHECKED_IN"),
              ).length,
            );
          }
        }
      }

      setFestival((prev) => {
        if (prev && prev.slug === slug) {
          const nextMods = prev.modules.map((m) => {
            const lm = localModById.get(m.id);
            if (!lm) return m;
            return {
              ...m,
              ...(lm.live_status ? { live_status: lm.live_status } : {}),
              ...(lm.live_started_at !== undefined ? { live_started_at: lm.live_started_at } : {}),
              ...(lm.live_ended_at !== undefined ? { live_ended_at: lm.live_ended_at } : {}),
              ...(lm.version !== undefined ? { version: lm.version } : {}),
            };
          });
          return {
            ...prev,
            ...(localFest
              ? {
                  status: localFest.status as FestivalDetail["status"],
                  is_published: localFest.is_published,
                  public_intake_open: localFest.public_intake_open,
                  max_sports_per_person: localFest.max_sports_per_person,
                  max_cultural_per_person: localFest.max_cultural_per_person,
                  max_total_per_person: localFest.max_total_per_person,
                  version: localFest.version ?? prev.version,
                }
              : {}),
            modules: nextMods,
          };
        }
        if (!localFest) return prev === undefined ? null : prev;
        return {
          id: localFest.id,
          slug: localFest.slug,
          title: localFest.title,
          title_hi: localFest.title_hi,
          description: localFest.description,
          description_hi: localFest.description_hi,
          start_date: localFest.start_date,
          end_date: localFest.end_date,
          venue: localFest.venue,
          venue_hi: localFest.venue_hi,
          cover_url: localFest.cover_url ?? null,
          is_published: localFest.is_published,
          is_casual_bucket: Boolean(localFest.is_casual_bucket),
          is_practice: Boolean(localFest.is_practice),
          is_current: Boolean(localFest.is_current),
          volunteers_open: Boolean(localFest.volunteers_open),
          phase: localFest.status,
          status: localFest.status as FestivalDetail["status"],
          event_type: localFest.event_type ?? null,
          who_can_join: localFest.who_can_join,
          public_intake_open: localFest.public_intake_open,
          entries_open_at: localFest.entries_open_at,
          entries_close_at: localFest.entries_close_at,
          lists_locked: localFest.lists_locked,
          max_sports_per_person: localFest.max_sports_per_person,
          max_cultural_per_person: localFest.max_cultural_per_person,
          max_total_per_person: localFest.max_total_per_person,
          modules_count: localMods.length,
          activities: [],
          version: localFest.version ?? 0,
          updated_at: localFest.updated_at ?? "",
          modules: localMods.map((lm) => ({
            id: lm.id,
            festival_id: lm.festival_id,
            name: lm.name,
            name_hi: lm.name_hi,
            slug: lm.slug,
            kind: lm.kind as ActivityModule["kind"],
            entry_kind: lm.entry_kind || "SOLO",
            template_type: lm.template_type as ActivityModule["template_type"],
            template_config: lm.template_config,
            rules_summary: lm.rules_summary,
            rules_summary_hi: lm.rules_summary_hi,
            display_order: lm.display_order,
            live_status: lm.live_status ?? "UPCOMING",
            live_started_at: lm.live_started_at ?? null,
            live_ended_at: lm.live_ended_at ?? null,
            categories_count: lm.categories_count ?? 0,
            open_categories_count: lm.open_categories_count ?? 0,
            only_open_category: (lm.only_open_category ??
              null) as FestivalDetail["modules"][number]["only_open_category"],
            registrations_count: lm.registrations_count ?? 0,
            has_existing_scores: false,
            categories: groupsOf.get(lm.id) ?? [],
            coordinators: [],
            version: lm.version ?? 0,
            updated_at: lm.updated_at ?? "",
          })),
        };
      });
      try {
        const raw = window.localStorage.getItem(`moc_pending_edits_count:${slug}`);
        if (raw != null && /^\d+$/.test(raw)) {
          setPendingEditsCount(Number(raw));
        }
        const rawClaims = window.localStorage.getItem(`moc_pending_claims_count:${slug}`);
        if (rawClaims != null && /^\d+$/.test(rawClaims)) {
          setPendingClaimsCount(Number(rawClaims));
        }
      } catch {
        // Ignore storage errors.
      }
    } catch {
      setFestival((prev) => (prev === undefined ? null : prev));
    }
  }, [slug]);

  const refreshPendingEditsCount = useCallback(async () => {
    if (!isOnline || (typeof navigator !== "undefined" && !navigator.onLine)) return;
    const er = await fetchFestivalEditSuggestions(slug, { status: "PENDING" }).catch(() => null);
    if (er && er.ok && er.data) {
      const next = er.data.counts.pending;
      setPendingEditsCount(next);
      try {
        window.localStorage.setItem(`moc_pending_edits_count:${slug}`, String(next));
      } catch {
        // Ignore storage errors.
      }
    }
  }, [isOnline, slug]);

  const refreshPendingExtraCounts = useCallback(async () => {
    if (!isOnline || (typeof navigator !== "undefined" && !navigator.onLine)) return;
    const [claimsRes, nomsRes] = await Promise.all([
      fetchFestivalIdentityClaims(slug, { status: "PENDING" }).catch(() => null),
      apiFetch<TalentNominationListResponse>(
        `/api/v1/festivals/${encodeURIComponent(slug)}/talent-nominations/?status=PENDING`,
      ).catch(() => null),
    ]);
    if (claimsRes && claimsRes.ok && claimsRes.data) {
      const nextClaims = claimsRes.data.counts.pending;
      setPendingClaimsCount(nextClaims);
      try {
        window.localStorage.setItem(`moc_pending_claims_count:${slug}`, String(nextClaims));
      } catch {
        // Ignore storage errors.
      }
    }
    if (nomsRes && nomsRes.ok && nomsRes.data) {
      setPendingNominationsCount(nomsRes.data.counts.pending);
    }
  }, [isOnline, slug]);

  // Only those who check entries get these numbers: nobody else needs to ask for them.
  const asks = Boolean(session.is_global_admin) || isMemberStaff(session.profile?.roles);
  const loadFestival = useCallback(async () => {
    if (isOnline) {
      const res = await fetchFestivalDetail(slug).catch(() => null);
      if (res && res.ok && res.data) {
        setFestival(res.data);
        void cacheFestivalLocal(res.data);
        if (!asks) return;
        void orOffline(fetchEventDashboard(slug)).then((r) => {
          if (r.ok && r.data) setBoard(r.data);
        });
        void fetchFestivalRequests(slug, { status: "WAITING" })
          .then((rr) => {
            if (rr.ok && rr.data) setWaitingCount(rr.data.counts.waiting);
          })
          .catch(() => {});
        void fetchVerificationSummary(slug)
          .then((vr) => {
            if (vr.ok && vr.data) {
              setWaitingCount(vr.data.counts.waiting_requests);
              setUnpairedCount(vr.data.counts.unpaired_doubles);
            }
          })
          .catch(() => {});
        void refreshPendingEditsCount();
        void refreshPendingExtraCounts();
        return;
      }
      if (res && (res.status === 404 || res.status === 403 || res.status === 401)) {
        setFestival(null);
        return;
      }
    }
    await applyLocalFestivalFallback();
  }, [asks, isOnline, slug, cacheFestivalLocal, applyLocalFestivalFallback, refreshPendingEditsCount, refreshPendingExtraCounts]);

  useEffect(() => {
    void loadFestival();
  }, [loadFestival]);

  const mayManage = useMemo(() => {
    if (session.is_global_admin) return true;
    const scope = manageScope(session.profile?.roles);
    return scope.all || (festival ? scope.eventIds.includes(festival.id) : false);
  }, [session.is_global_admin, session.profile?.roles, festival]);
  const mayReview =
    mayManage ||
    (session.profile?.roles ?? []).some((r) => r.role === "MEMBER_MANAGER" && !r.scope_festival_id && !r.scope_module_id);
  const works = useWorksHere(festival?.id);
  const oneMatch = !session.is_global_admin && onlyScoresMatches(session.profile?.roles);
  const control = works && !oneMatch;

  useEffect(() => {
    let here = true;
    if (mayManage) {
      setVolunteers((old) => old ?? 0);
      void orOffline(fetchVolunteers(slug)).then((res) => {
        if (here && res.ok && res.data) setVolunteers(res.data.waiting);
      });
    } else setVolunteers(null);
    void orOffline(fetchNewsDesk(slug)).then(async (res) => {
      // Without internet: whoever could write before still can.
      const count =
        res.ok && res.data
          ? res.data.can_post
            ? res.data.waiting
            : 0
          : res.status === 0 && (await getMeta<unknown>(`news_write:${slug}`, null))
            ? 0
            : null;
      if (here) setNews(count);
    });
    return () => {
      here = false;
    };
    // Loaded again with the event, so that the numbers of the menu go down after a decision.
  }, [slug, mayManage, festival]);

  const keep = useCallback(
    (name: "edits" | "claims", n: number) => {
      try {
        window.localStorage.setItem(`moc_pending_${name}_count:${slug}`, String(n));
      } catch {
        // Ignore storage errors.
      }
    },
    [slug],
  );
  const onEditCounts = useCallback(
    (c: Counts) => {
      setPendingEditsCount(c.pending);
      keep("edits", c.pending);
    },
    [keep],
  );
  const onClaimCounts = useCallback(
    (c: Counts) => {
      setPendingClaimsCount(c.pending);
      keep("claims", c.pending);
    },
    [keep],
  );
  const onNominationCounts = useCallback((c: { pending: number }) => setPendingNominationsCount(c.pending), []);

  const say = useCallback((message: string | null, error?: string | null) => {
    setSaid(error ? { text: error, bad: true } : message ? { text: message, bad: false } : null);
  }, []);
  const changed = useCallback(
    async (message: string | null, error?: string | null) => {
      say(message, error);
      await loadFestival();
    },
    [say, loadFestival],
  );

  const groups = useMemo<DeskGroupRow[]>(() => (board ? board.groups : festival ? groupsOf(festival) : []), [board, festival]);

  const desk: EventDesk = {
    slug,
    festival,
    board,
    reload: loadFestival,
    waiting: {
      entries: waitingCount,
      edits: pendingEditsCount,
      claims: pendingClaimsCount,
      nominations: pendingNominationsCount,
      all: waitingCount + pendingEditsCount + pendingClaimsCount + pendingNominationsCount,
    },
    unpaired: unpairedCount,
    volunteers,
    news,
    may: { manage: mayManage, review: mayReview, own: Boolean(session.is_global_admin), control, results: works && !oneMatch },
    setWaitingEntries: setWaitingCount,
    onEditCounts,
    onClaimCounts,
    onNominationCounts,
    refreshEdits: refreshPendingEditsCount,
    refreshOthers: refreshPendingExtraCounts,
    groups,
    said,
    say,
    changed,
    find,
    setFind,
  };
  return <Context.Provider value={desk}>{children}</Context.Provider>;
}
