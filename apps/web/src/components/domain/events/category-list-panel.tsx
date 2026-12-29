"use client";

import type {
  CategoryDetail,
  EventCategory,
  EventRegistrationPublic,
} from "@moc-community/api-client";
import { ChevronUp, Download, Lock, Pencil, Plus, Printer, Search, Trash2, Upload, UserPlus, Users } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { Do, Go, Mark, SMALL } from "@/components/domain/event-desk/bits";
import { BUTTON, DARK, INPUT, LINE } from "@/components/domain/news/bits";
import { EntryDetailsSheet } from "@/components/domain/events/entry-details-sheet";
import { EnterManySheet } from "@/components/domain/events/enter-many-sheet";
import { PairEntrySheet } from "@/components/domain/events/pair-entry-sheet";
import { PartnerSheet } from "@/components/domain/events/partner-sheet";
import { TeamBuilder } from "@/components/domain/events/team-builder";
import { isTeamType } from "@/lib/events/signup";
import { useSync } from "@/components/domain/sync-provider";
import { useSaveProblem } from "@/components/domain/use-save-problem";
import { Link } from "@/i18n/routing";
import type { EntryGroup, EntryPerson } from "@/lib/entries";
import { findEntries } from "@/lib/entry-find";
import {
  createCategoryRegistration,
  deleteRegistration,
  drawAction,
  fetchCategoryDetail,
} from "@/lib/events/api";
import { combineCategoryPair } from "@/lib/events/intake-api";
import { getEntriesFile } from "@/lib/events/files-api";
import { localDb, type LocalRegistrationRecord } from "@/lib/offline/db";
import {
  enqueueMemberMutation,
  enqueueRegistrationMutation,
  generateUuidV4,
  saveAnswer,
} from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { mediaPath } from "@/lib/site/shared";
import { plainError } from "@/lib/connection";
import { LoadingBox } from "@/components/ui/loading-box";

type RegistrationWarning = { code: string; genders?: string[] };
/** What else one person does at the event, for staff. */
export interface AlsoPlays {
  also: string;
  /** Maybe entered twice, or in too many games. */
  check: "" | "same" | "limit";
  /** The partner's name that somebody wrote, by the entry that looks. */
  wished: Readonly<Record<string, string>>;
  /** What the search looks through: the name in both scripts, village, phone and number. */
  find: string;
}
const ROW =
  "grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 lg:grid-cols-[minmax(0,2.2fr)_minmax(0,1.1fr)_minmax(0,1.8fr)_minmax(0,1.2fr)_6.75rem]";
/** So many rows at once; the rest opens with one tap. */
const FIRST = 20;

type StaffRegistrationRecord = LocalRegistrationRecord & { notes?: string };

function hasMixedDoublesSameGenderWarning(data: unknown): boolean {
  if (!data || typeof data !== "object") return false;
  const warnings = (data as { warnings?: unknown }).warnings;
  if (!Array.isArray(warnings)) return false;
  return warnings.some(
    (w): w is RegistrationWarning =>
      typeof w === "object" &&
      w !== null &&
      (w as { code?: unknown }).code === "mixed_doubles_same_gender",
  );
}

/** Spec 022 US2: who is entered in one group, and every way to add, change or take out an entry. */
export function CategoryListPanel({
  eventSlug,
  category,
  people,
  eventStartDate,
  also,
  importHref,
  emptyHref,
  matchesHref,
  peopleHref,
  frozen: listsFrozen = false,
  showStaffNotes = true,
  onChanged,
}: {
  eventSlug: string;
  category: EventCategory;
  people: EntryPerson[];
  eventStartDate: string | null;
  /** By the id of the member. */
  also?: ReadonlyMap<string, AlsoPlays>;
  /** Only for whoever may bring in lists. */
  importHref?: string;
  /** Where all names of this list go at once. */
  emptyHref?: string;
  /** Where a match can be given to the other side. */
  matchesHref: string;
  /** Where people who may be the same person are compared. */
  peopleHref: string;
  /** The final lists are locked for this person: they see the list and cannot change it. */
  frozen?: boolean;
  showStaffNotes?: boolean;
  onChanged?: () => void | Promise<void>;
}) {
  const t = useTranslations("eventLists");
  const tGame = useTranslations("desk.game");
  const tPartner = useTranslations("partner");
  const tManager = useTranslations("eventManager");
  const tListBuilder = useTranslations("listBuilder");
  const tRegExcel = useTranslations("registrationExcel");
  const locale = useLocale();
  const { session, isLoading: authLoading } = useAuth();
  const { syncNow, refreshLocalState } = useSync();
  const saveProblem = useSaveProblem();
  const newGuest = useRef<{ name: string; member: string; entry: string } | null>(null);
  const canManageNotes =
    showStaffNotes && Boolean(session.is_global_admin);
  // The same people may enter others (can_enter_people in the API); the rest only read the list.
  const frozen = listsFrozen || !session.is_global_admin;

  const [detail, setDetail] = useState<CategoryDetail | null>(null);
  const [localRegs, setLocalRegs] = useState<StaffRegistrationRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [adding, setAdding] = useState(false);
  const [all, setAll] = useState(false);
  const [search, setSearch] = useState("");
  const [enterManyOpen, setEnterManyOpen] = useState(false);
  const [pairOpen, setPairOpen] = useState(false);
  const [selectedUnpaired, setSelectedUnpaired] = useState<string[]>([]);
  const [combining, setCombining] = useState(false);
  /** The player whose partner is being chosen. */
  const [partnerFor, setPartnerFor] = useState<StaffRegistrationRecord | null>(null);
  const [guestName, setGuestName] = useState("");
  const [guestVillage, setGuestVillage] = useState("");
  const [guestNotes, setGuestNotes] = useState("");
  const [addingGuest, setAddingGuest] = useState(false);
  /** The entry whose details are open. */
  const [editing, setEditing] = useState<string | null>(null);
  const [confirmRemove, setConfirmRemove] = useState<StaffRegistrationRecord | null>(null);
  const [lockedGuard, setLockedGuard] = useState<{
    reg: EventRegistrationPublic;
    matchIds: string[];
  } | null>(null);
  const [busy, setBusy] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [sameGenderWarning, setSameGenderWarning] = useState(false);

  const load = useCallback(async () => {
    const cached = (await localDb.registrations
      .where("category_id")
      .equals(category.id)
      .toArray()
      .catch(() => [])) as StaffRegistrationRecord[];
    setLocalRegs(cached);

    const res = await fetchCategoryDetail(category.id).catch(() => null);
    if (res && res.ok && res.data) {
      setDetail(res.data);
      const serverRegs = (res.data.registrations ?? []) as unknown as StaffRegistrationRecord[];
      if (serverRegs.length) {
        const latestLocal = (await localDb.registrations
          .where("category_id")
          .equals(category.id)
          .toArray()
          .catch(() => cached)) as StaffRegistrationRecord[];
        const localById = new Map<string, StaffRegistrationRecord>(
          latestLocal.map((r) => [r.id, r]),
        );
        // Public CategoryDetail omits staff-only notes; preserve locally stored/synced notes
        // only when the current user is permitted to manage notes.
        const mergedRegs: StaffRegistrationRecord[] = serverRegs.map((r) => {
          const existing = localById.get(r.id);
          const hasServerNotes =
            Object.prototype.hasOwnProperty.call(r, "notes") && r.notes !== undefined;
          if (!canManageNotes) {
            if (!hasServerNotes) return r;
            const stripped = { ...r };
            delete stripped.notes;
            return stripped;
          }
          if (!hasServerNotes && existing && existing.notes !== undefined) {
            return { ...r, notes: existing.notes };
          }
          return r;
        });
        if (!authLoading) {
          await localDb.registrations.bulkPut(mergedRegs).catch(() => {});
        }
        setLocalRegs((prev) => {
          const byId = new Map<string, StaffRegistrationRecord>(prev.map((p) => [p.id, p]));
          for (const m of mergedRegs) byId.set(m.id, m);
          return Array.from(byId.values());
        });
      }
    }
    setLoading(false);
  }, [category.id, canManageNotes, authLoading]);

  useEffect(() => {
    setLoading(true);
    setSameGenderWarning(false);
  }, [category.id]);

  useEffect(() => {
    void load();
  }, [load]);

  const registrations = useMemo(() => {
    const byId = new Map<string, StaffRegistrationRecord>();
    const localById = new Map<string, StaffRegistrationRecord>(localRegs.map((r) => [r.id, r]));
    const serverRegs = (detail?.registrations ?? []) as unknown as StaffRegistrationRecord[];
    const stripNotes = (rec: StaffRegistrationRecord): StaffRegistrationRecord => {
      if (!Object.prototype.hasOwnProperty.call(rec, "notes") && rec.notes === undefined) {
        return rec;
      }
      const copy = { ...rec };
      delete copy.notes;
      return copy;
    };
    for (const r of serverRegs) {
      if (!canManageNotes) {
        byId.set(r.id, stripNotes(r));
        continue;
      }
      const localMatch = localById.get(r.id);
      const hasServerNotes =
        Object.prototype.hasOwnProperty.call(r, "notes") && r.notes !== undefined;
      byId.set(
        r.id,
        !hasServerNotes && localMatch && localMatch.notes !== undefined
          ? { ...r, notes: localMatch.notes }
          : r,
      );
    }
    // Include offline/unsynced walk-in entries stored locally in Dexie (version === 0 or offline).
    for (const r of localRegs) {
      if (!byId.has(r.id) && (r.version === 0 || !detail)) {
        byId.set(r.id, canManageNotes ? r : stripNotes(r));
      }
    }
    return Array.from(byId.values()).filter(
      (r) => r.status === "REGISTERED" || r.status === "CHECKED_IN",
    );
  }, [detail, localRegs, canManageNotes]);

  const searching = search.trim() !== "";
  const found = useMemo(() => findEntries(registrations, search, (id) => also?.get(id)?.find), [registrations, search, also]);

  const unpaired = useMemo(
    () => registrations.filter((r) => r.needs_partner),
    [registrations],
  );

  const toggleUnpaired = (id: string) => {
    setSelectedUnpaired((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id);
      if (prev.length >= 2) return [prev[1], id];
      return [...prev, id];
    });
  };

  const handleCombinePair = async () => {
    if (selectedUnpaired.length !== 2) return;
    setCombining(true);
    setError(null);
    setSameGenderWarning(false);
    const res = await combineCategoryPair(category.id, {
      registration_a_id: selectedUnpaired[0],
      registration_b_id: selectedUnpaired[1],
    });
    setCombining(false);
    if (!res.ok) {
      setError(plainError(res) || t("combineFailed"));
      return;
    }
    setSelectedUnpaired([]);
    setNotice(t("pairCombined"));
    setSameGenderWarning(hasMixedDoublesSameGenderWarning(res.data));
    await refreshAll();
  };

  const enteredIds = useMemo(() => {
    const ids = new Set<string>();
    for (const r of registrations) {
      if (r.member_id) ids.add(r.member_id);
      for (const tm of r.team_members ?? []) {
        if (typeof tm.member_id === "string" && tm.member_id) ids.add(tm.member_id);
      }
    }
    return ids;
  }, [registrations]);

  const villages = useMemo(
    () => [...new Set([...people.map((p) => p.village_unit), ...registrations.map((r) => r.village_unit)].map((v) => (v ?? "").trim()).filter(Boolean))].sort(),
    [people, registrations],
  );

  const entryGroup: EntryGroup = useMemo(
    () => ({
      age_min: category.age_min ?? category.division?.age_min ?? null,
      age_max: category.age_max ?? category.division?.age_max ?? null,
      gender: category.gender_filter || category.division?.gender || "",
      age_on: eventStartDate,
      age_group_filter: category.age_group_filter ?? "",
      gender_filter: category.gender_filter ?? "",
    }),
    [category, eventStartDate],
  );

  const listName = pickField(locale, category, "name");
  const entryType = category.entry_type ?? "SOLO";

  const refreshAll = async () => {
    await load();
    await onChanged?.();
  };

  const handleQuickWalkIn = async (e: React.FormEvent) => {
    e.preventDefault();
    const clean = guestName.trim();
    if (!clean) return;
    const village = guestVillage.trim().replace(/\s+/g, " ");
    const cleanNotes = canManageNotes ? guestNotes.trim().slice(0, 500) : "";
    setAddingGuest(true);
    setError(null);
    setNotice(null);
    setSameGenderWarning(false);

    if (entryType === "SOLO") {
      try {
        // The same ids when a save is tried again, so that a lost answer never makes two.
        if (newGuest.current?.name !== `${clean}|${village}`) {
          newGuest.current = { name: `${clean}|${village}`, member: generateUuidV4(), entry: generateUuidV4() };
        }
        const { member: guestMemberId, entry: regId } = newGuest.current;
        const memberQueued = await enqueueMemberMutation({
          entityId: guestMemberId,
          shown: null,
          baseVersion: 0,
          payload: { full_name: clean, is_guest_profile: true, ...(village ? { village_unit: village } : {}) },
          localRecord: {
            id: guestMemberId,
            full_name: clean,
            is_guest_profile: true,
            ...(village ? { village_unit: village } : {}),
            scope: "guest",
            version: 0,
          },
          summary: clean,
        });
        const queued = await enqueueRegistrationMutation({
          entityId: regId,
          shown: null,
          baseVersion: 0,
          payload: {
            category_id: category.id,
            member_id: guestMemberId,
            status: "CHECKED_IN",
            ...(cleanNotes ? { notes: cleanNotes } : {}),
          },
          localRecord: {
            id: regId,
            category_id: category.id,
            member_id: guestMemberId,
            display_name: clean,
            is_guest: true,
            village_unit: village,
            status: "CHECKED_IN",
            version: 0,
            ...(cleanNotes ? { notes: cleanNotes } : {}),
          } as StaffRegistrationRecord,
          summary: `${clean} (${listName})`,
        });
        await syncNow().catch(() => null);
        const refused = [await saveAnswer(memberQueued.mutation_id), await saveAnswer(queued.mutation_id)].find(Boolean);
        await refreshLocalState();
        if (refused) {
          setError(refused === "generic" ? t("addError") : saveProblem(refused));
        } else {
          newGuest.current = null;
          setGuestName("");
          setGuestVillage("");
          setGuestNotes("");
          setNotice(t("guestAddedSynced", { name: clean }));
        }
        await refreshAll();
      } catch {
        setError(t("addError"));
      } finally {
        setAddingGuest(false);
      }
      return;
    }

    const res = await createCategoryRegistration(category.id, {
      team_name: clean,
      teammates: [{ guest_name: clean }],
      performance_title: "",
      ...(cleanNotes ? { notes: cleanNotes } : {}),
    });
    setAddingGuest(false);
    if (!res.ok) {
      setError(plainError(res) || t("addError"));
      return;
    }
    setSameGenderWarning(hasMixedDoublesSameGenderWarning(res.data));
    setGuestName("");
    setGuestNotes("");
    await refreshAll();
  };

  const handleRemove = async (reg: LocalRegistrationRecord) => {
    setConfirmRemove(null);
    setBusy(true);
    setError(null);
    setNotice(null);
    const res = await deleteRegistration(reg.id);
    setBusy(false);
    if (res.status === 409) {
      setLockedGuard({
        reg: reg as unknown as EventRegistrationPublic,
        matchIds: res.data?.match_ids ?? [],
      });
      return;
    }
    if (!res.ok) {
      setError(plainError(res) || t("removeError"));
      return;
    }
    await localDb.registrations.delete(reg.id).catch(() => {});
    setNotice(t("removedNote", { name: reg.display_name }));
    await refreshAll();
  };

  const handleUnlockDraw = async () => {
    if (!lockedGuard) return;
    setBusy(true);
    setError(null);
    const res = await drawAction(category.id, "unlock");
    setBusy(false);
    if (!res.ok) {
      setError(plainError(res) || t("unlockFailed"));
      return;
    }
    setLockedGuard(null);
    setNotice(t("drawUnlocked"));
    await refreshAll();
  };

  const handleExportGroupExcel = async () => {
    setExporting(true);
    setError(null);
    setNotice(null);
    try {
      const res = await getEntriesFile(eventSlug, "xlsx", { group: category.id, lang: locale });
      if (!res.ok) {
        if (res.status === 401) setError(tManager("exportExcelUnauthorized"));
        else if (res.status === 403) setError(tManager("exportExcelForbidden"));
        else setError(tManager("exportExcelFailed"));
        return;
      }
      setNotice(tManager("exportExcelDone"));
    } catch {
      setError(tManager("exportExcelFailed"));
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2.5">
        {!frozen && (
          <Do
            look="dark"
            icon={adding ? ChevronUp : Plus}
            aria-expanded={adding}
            onClick={() => setAdding((v) => !v)}
            className="max-sm:w-full"
          >
            {tGame(adding ? "addClose" : "add")}
          </Do>
        )}
        {!frozen && importHref && (
          <Go href={importHref} icon={Upload}>
            {tGame("import")}
          </Go>
        )}
        <Do icon={Download} disabled={exporting} onClick={() => void handleExportGroupExcel()}>
          {exporting ? tManager("exportGroupExcelDownloading") : tGame("download")}
        </Do>
        <Go href={`/events/${eventSlug}/participants/print`} icon={Printer}>
          {tGame("print")}
        </Go>
        {!frozen && emptyHref && registrations.length > 1 && (
          <Go href={emptyHref} icon={Trash2}>
            {tGame("removeAll", { count: registrations.length })}
          </Go>
        )}
      </div>

      <div className={cn("space-y-3 rounded-xl border border-border p-3.5", (!adding || frozen) && "hidden")}>
      {/* Add controls tailored to Singles / Doubles / Teams */}
      {!frozen && <div className="flex flex-wrap gap-2.5">
        {entryType === "SOLO" && (
          <>
            <button
              type="button"
              onClick={() => setEnterManyOpen(true)}
              className={cn(BUTTON, SMALL, LINE)}
            >
              <UserPlus className="h-4 w-4" />
              {t("pickPeople")}
            </button>
          </>
        )}

        {entryType === "DOUBLES" && (
          <button
            type="button"
            onClick={() => setPairOpen(true)}
            className={cn(BUTTON, SMALL, LINE)}
          >
            <Users className="h-4 w-4" />
            {t("addPair")}
          </button>
        )}

        {entryType === "TEAM" && (
          <Link
            href={`/work/teams/enter/${category.id}`}
            className={cn(BUTTON, SMALL, LINE)}
          >
            <Users className="h-4 w-4" />
            {t("enterTeam")}
          </Link>
        )}
      </div>}

      {!frozen && (entryType === "SOLO" || entryType === "GROUP") && (
        <form onSubmit={(e) => void handleQuickWalkIn(e)} className="space-y-2">
          <div className="flex flex-wrap gap-2">
            <input
              value={guestName}
              onChange={(e) => setGuestName(e.target.value)}
              placeholder={entryType === "SOLO" ? t("quickWalkInHint") : t("quickGroupHint")}
              className="min-h-12 flex-1 rounded-lg border border-border bg-background px-3 text-base"
            />
            <button
              type="submit"
              disabled={addingGuest || !guestName.trim()}
              className={cn(BUTTON, SMALL, DARK)}
            >
              <Plus className="h-4 w-4" />
              {entryType === "SOLO" ? t("addGuest") : t("add")}
            </button>
          </div>
          {entryType === "SOLO" && (
            <label className="block space-y-1">
              <span className="text-base font-semibold text-muted-foreground">{t("guestVillage")}</span>
              <input
                value={guestVillage}
                onChange={(e) => setGuestVillage(e.target.value)}
                maxLength={120}
                list="entry-villages"
                autoComplete="off"
                className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
              />
              <datalist id="entry-villages">
                {villages.map((v) => (
                  <option key={v} value={v} />
                ))}
              </datalist>
            </label>
          )}
          {canManageNotes && (
            <label className="block space-y-1">
              <span className="text-base font-semibold text-muted-foreground">
                {tRegExcel("notesLabel")}
              </span>
              <input
                value={guestNotes}
                onChange={(e) => setGuestNotes(e.target.value)}
                maxLength={500}
                placeholder={tRegExcel("notesPlaceholder")}
                aria-label={tRegExcel("notesLabel")}
                className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
              />
            </label>
          )}
        </form>
      )}

      </div>

      {error && (
        <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 text-base font-semibold text-destructive">
          {error}
        </p>
      )}
      {notice && (
        <p role="status" className="rounded-lg bg-emerald-100 px-3 py-2 text-base font-semibold text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
          {notice}
        </p>
      )}
      {sameGenderWarning && (
        <p
          role="status"
          className="rounded-lg border border-amber-300 bg-amber-100 px-3 py-2.5 text-base font-semibold text-amber-950 dark:border-amber-800 dark:bg-amber-950/60 dark:text-amber-100"
        >
          {tListBuilder("mixedDoublesSameGenderWarning")}
        </p>
      )}

      {!frozen && isTeamType(entryType) && unpaired.length > 0 && (
        <TeamBuilder
          categoryId={category.id}
          singles={unpaired}
          teams={registrations.filter((r) => !r.needs_partner && !r.member_id)}
          onDone={async (message) => {
            setNotice(message);
            await refreshAll();
          }}
        />
      )}

      {!frozen && entryType === "DOUBLES" && unpaired.length > 0 && (
        <div className="space-y-3 rounded-xl border border-amber-300 bg-amber-50/70 p-4 dark:bg-amber-950/30">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-base font-semibold text-amber-950 dark:text-amber-100">
              {t("unpairedWarning", { count: unpaired.length })}
            </p>
            <button
              type="button"
              disabled={combining || selectedUnpaired.length !== 2}
              onClick={() => void handleCombinePair()}
              className={cn(BUTTON, SMALL, DARK)}
            >
              <Users className="h-4 w-4" />
              {t("pairTheseTwo")}
            </button>
          </div>
          <div className="flex flex-wrap gap-2">
            {unpaired.map((u) => {
              const active = selectedUnpaired.includes(u.id);
              return (
                <button
                  key={u.id}
                  type="button"
                  onClick={() => toggleUnpaired(u.id)}
                  className={`min-h-12 rounded-full border px-3 text-base font-medium ${
                    active
                      ? "border-foreground bg-foreground text-background"
                      : "border-border bg-card"
                  }`}
                >
                  {u.display_name}
                  {u.village_unit ? ` (${u.village_unit})` : ""}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {loading ? (
        <LoadingBox className="h-24 rounded-xl bg-muted" />
      ) : registrations.length === 0 ? (
        <p className="rounded-xl border border-dashed border-border p-5 text-center text-base text-muted-foreground">
          {t("emptyList")}
        </p>
      ) : (
        <>
        {registrations.length > 1 && (
          <div className="space-y-1.5">
            <div className="relative sm:max-w-md">
              <Search className="pointer-events-none absolute left-3.5 top-1/2 h-5 w-5 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                aria-label={tGame("search.label", { group: listName })}
                placeholder={tGame("search.hint")}
                autoComplete="off"
                className={cn(INPUT, "min-h-12 pl-11")}
              />
            </div>
            <p role="status" className="text-muted-foreground empty:hidden">
              {searching && (found.length ? tGame("search.found", { count: found.length, total: registrations.length }) : tGame("search.none"))}
            </p>
          </div>
        )}
        {found.length > 0 && <>
        {/* The names of the columns, on a computer. */}
        <div aria-hidden="true" className={cn(ROW, "hidden border-b border-border pb-1 font-semibold text-muted-foreground lg:grid")}>
          <span className="pl-9">{tGame("col.name")}</span>
          <span>{tGame("col.village")}</span>
          <span>{also ? tGame("col.also") : ""}</span>
          <span>{tGame("col.check")}</span>
          <span />
        </div>
        <ul className="!mt-0 divide-y divide-border border-b border-border">
          {found.slice(0, all || searching ? undefined : FIRST).map(({ entry: reg, number, players }) => {
            const about = reg.member_id ? also?.get(reg.member_id) : undefined;
            const village =
              reg.village_unit ||
              [...new Set((reg.team_members ?? []).map((tm) => String((tm as { village_unit?: string }).village_unit ?? "")).filter(Boolean))].join(", ");
            const avatar = mediaPath(reg.avatar_url);
            const partnerAvatars = (reg.team_members ?? [])
              .map((tm) => ({ name: tm.display_name, url: mediaPath(tm.avatar_url) }))
              .filter((p) => Boolean(p.url));
            return (
              <li
                key={reg.id}
                className={cn(ROW, "min-h-14 py-2")}
              >
                <div className="flex min-w-0 items-center gap-3">
                  <span className="w-6 shrink-0 text-right text-base font-bold text-muted-foreground tabular-nums">
                    {number}.
                  </span>
                  {avatar ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={avatar}
                      alt={reg.display_name}
                      className="h-9 w-9 shrink-0 rounded-full border border-border object-cover"
                    />
                  ) : partnerAvatars.length > 0 ? (
                    <div className="flex shrink-0 -space-x-2">
                      {partnerAvatars.slice(0, 2).map((p, idx) => (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img
                          key={`${reg.id}-p-${idx}`}
                          src={p.url!}
                          alt={p.name}
                          className="h-8 w-8 rounded-full border-2 border-background object-cover"
                        />
                      ))}
                    </div>
                  ) : null}
                  <div className="min-w-0">
                    <p className="break-words text-base font-semibold">{reg.display_name}</p>
                    {village && (
                      <p className="break-words text-muted-foreground lg:hidden">{village}</p>
                    )}
                    {about?.also && <p className="break-words text-muted-foreground lg:hidden">{tGame("alsoPlays", { what: about.also })}</p>}
                    {reg.team_members && reg.team_members.length > 0 && (
                      <p className="break-words text-muted-foreground">
                        {reg.team_members.map((tm, i) => (
                          <span key={i}>
                            {i > 0 && " · "}
                            {players.has(i) ? <mark className="rounded bg-accent px-1 font-bold text-accent-foreground">{tm.display_name}</mark> : tm.display_name}
                          </span>
                        ))}
                      </p>
                    )}
                    {canManageNotes && reg.notes && (
                      <p className="mt-0.5 break-words text-base text-muted-foreground">
                        <span className="font-semibold">{tRegExcel("notesLabel")}:</span>{" "}
                        {reg.notes}
                      </p>
                    )}
                  </div>
                </div>
                <span className="hidden min-w-0 break-words text-muted-foreground lg:block">{village}</span>
                <span className="hidden min-w-0 break-words text-muted-foreground lg:block">{about?.also}</span>
                <div className="col-span-2 flex flex-wrap gap-1.5 pl-9 empty:hidden lg:col-span-1 lg:pl-0 lg:empty:block">
                  {!frozen && entryType === "TEAM" && !reg.member_id && (
                    <Go
                      href={`/work/teams/enter/${category.id}?entry=${reg.id}`}
                      icon={UserPlus}
                      label={t("addPlayersTo", { name: reg.display_name })}
                    >
                      {t("addPlayers")}
                    </Go>
                  )}
                  {reg.needs_partner &&
                    (entryType === "DOUBLES" && !frozen ? (
                      <Do
                        icon={UserPlus}
                        aria-label={t("choosePartnerFor", { name: reg.display_name })}
                        onClick={() => setPartnerFor(reg)}
                        className="border-accent-foreground/40 bg-accent text-accent-foreground"
                      >
                        {t("lookingForPartner")}
                      </Do>
                    ) : (
                      <Mark mood="warn">{t(isTeamType(entryType) ? "lookingForTeam" : "lookingForPartner")}</Mark>
                    ))}
                  {reg.needs_partner && about?.wished[reg.id] && (
                    <p className="w-full break-words text-base">{tPartner("wish", { name: about.wished[reg.id] })}</p>
                  )}
                  {about?.check && (
                    <Link href={peopleHref} className="inline-flex min-h-12 items-center rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                      <Mark mood="warn">{tGame(`check.${about.check}`)}</Mark>
                    </Link>
                  )}
                </div>
                <div className="col-start-2 row-start-1 flex shrink-0 items-center gap-1.5 lg:col-start-5">
                  {canManageNotes && (
                    <button
                      type="button"
                      disabled={busy}
                      aria-label={t("editDetails", { name: reg.display_name })}
                      onClick={() => setEditing(reg.id)}
                      className="inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-lg border border-border text-muted-foreground hover:border-primary hover:text-primary"
                    >
                      <Pencil className="h-4 w-4" />
                    </button>
                  )}
                  {!frozen && <button
                    type="button"
                    disabled={busy}
                    aria-label={t("removePerson", { name: reg.display_name })}
                    onClick={() => setConfirmRemove(reg)}
                    className="inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-lg border border-border text-muted-foreground hover:border-destructive hover:text-destructive"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>}
                </div>
              </li>
            );
          })}
        </ul>
        </>}
        {!all && !searching && registrations.length > FIRST && (
          <Do onClick={() => setAll(true)} className="w-full">
            {tGame("showAll", { count: registrations.length })}
          </Do>
        )}
        </>
      )}

      {canManageNotes && editing && (
        <EntryDetailsSheet
          key={editing}
          slug={eventSlug}
          entryId={editing}
          villages={villages}
          onClose={() => setEditing(null)}
          onSaved={(name, notes) => {
            const id = editing;
            setEditing(null);
            setError(null);
            setNotice(t("detailsSaved", { name }));
            // The public list has no notes, so the copy that this page shows them from is corrected too.
            void localDb.registrations
              .update(id, { notes } as Partial<StaffRegistrationRecord>)
              .catch(() => 0)
              .then(refreshAll);
          }}
        />
      )}

      {partnerFor && (
        <PartnerSheet
          key={partnerFor.id}
          groupId={category.id}
          groupName={listName}
          entryId={partnerFor.id}
          name={partnerFor.display_name}
          looking={unpaired
            .filter((r) => r.id !== partnerFor.id)
            .map((r) => ({ entry: r.id, person: r.member_id, name: r.display_name, village: r.village_unit }))}
          inGroup={enteredIds}
          wish={(partnerFor.member_id && also?.get(partnerFor.member_id)?.wished[partnerFor.id]) || ""}
          onClose={() => {
            setPartnerFor(null);
            // Somebody else may have paired them meanwhile.
            void load();
          }}
          onSaved={(pair, data) => {
            setPartnerFor(null);
            setSelectedUnpaired([]);
            setError(null);
            setNotice(t("pairSaved", { pair }));
            setSameGenderWarning(hasMixedDoublesSameGenderWarning(data));
            void refreshAll();
          }}
        />
      )}

      {/* Confirm delete dialog */}
      {confirmRemove && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md space-y-4 rounded-xl bg-card p-5 shadow-xl">
            <p className="text-base font-semibold">
              {t("confirmRemove", { name: confirmRemove.display_name })}
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => void handleRemove(confirmRemove)}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-destructive px-4 font-bold text-white"
              >
                {t("remove")}
              </button>
              <button
                type="button"
                onClick={() => setConfirmRemove(null)}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg border border-border px-4 font-semibold"
              >
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Locked bracket warning modal (US2 AS4) */}
      {lockedGuard && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md space-y-4 rounded-xl bg-card p-5 shadow-xl">
            <div className="flex items-start gap-3">
              <Lock className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
              <div className="space-y-1">
                <h4 className="text-base font-bold">{t("lockedTitle")}</h4>
                <p className="text-base text-muted-foreground">
                  {t("lockedBody", { name: lockedGuard.reg.display_name })}
                </p>
              </div>
            </div>
            <div className="flex flex-col gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleUnlockDraw()}
                className="inline-flex min-h-12 w-full items-center justify-center rounded-[10px] bg-foreground px-4 text-base font-bold text-background"
              >
                {t("unlockDraw")}
              </button>
              <Link
                href={matchesHref}
                onClick={() => setLockedGuard(null)}
                className="inline-flex min-h-12 w-full items-center justify-center rounded-lg border border-border px-4 font-semibold"
              >
                {t("markWalkover")}
              </Link>
              <button
                type="button"
                onClick={() => setLockedGuard(null)}
                className="inline-flex min-h-12 w-full items-center justify-center rounded-lg px-4 text-base font-semibold text-muted-foreground"
              >
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}

      {entryType === "SOLO" && (
        <EnterManySheet
          open={enterManyOpen}
          onOpenChange={setEnterManyOpen}
          categoryId={category.id}
          groupName={listName}
          group={entryGroup}
          people={people}
          enteredIds={enteredIds}
          onDone={refreshAll}
        />
      )}

      {entryType === "DOUBLES" && (
        <PairEntrySheet
          open={pairOpen}
          onOpenChange={setPairOpen}
          categoryId={category.id}
          listName={listName}
          people={people}
          enteredMemberIds={enteredIds}
          onDone={refreshAll}
        />
      )}
    </div>
  );
}
