"use client";

import type {
  AuthSession,
  CategoryDetail,
  EventCategory,
  EventRegistrationPublic,
} from "@moc-community/api-client";
import { ChevronUp, Download, Lock, Pencil, Plus, Printer, Trash2, Upload, UserPlus, Users } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { Do, Go, Mark, SMALL } from "@/components/domain/event-desk/bits";
import { BUTTON, DARK, LINE } from "@/components/domain/news/bits";
import { EnterManySheet } from "@/components/domain/events/enter-many-sheet";
import { PairEntrySheet } from "@/components/domain/events/pair-entry-sheet";
import { TeamBuilder } from "@/components/domain/events/team-builder";
import { isTeamType } from "@/lib/events/signup";
import { useSync } from "@/components/domain/sync-provider";
import { Link } from "@/i18n/routing";
import type { EntryGroup, EntryPerson } from "@/lib/entries";
import {
  createCategoryRegistration,
  deleteRegistration,
  drawAction,
  fetchCategoryDetail,
} from "@/lib/events/api";
import { combineCategoryPair } from "@/lib/events/intake-api";
import { downloadRegistrationsExcel } from "@/lib/events/ops-api";
import { localDb, type LocalRegistrationRecord } from "@/lib/offline/db";
import {
  enqueueMemberMutation,
  enqueueRegistrationMutation,
  generateUuidV4,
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
}
const ROW =
  "grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 lg:grid-cols-[minmax(0,2.2fr)_minmax(0,1.1fr)_minmax(0,1.8fr)_minmax(0,1.2fr)_6.75rem]";
/** So many rows at once; the rest opens with one tap. */
const FIRST = 20;

type StaffRegistrationRecord = LocalRegistrationRecord & { notes?: string };

function canManageNotesForSession(
  session: AuthSession,
  festivalId: string | undefined,
  moduleId: string | undefined,
): boolean {
  if (session.is_global_admin) return true;
  const roles = session.profile?.roles ?? [];
  return roles.some((r) => {
    const isGlobal = !r.scope_festival_id && !r.scope_module_id;
    const isFest = Boolean(
      festivalId && r.scope_festival_id === festivalId && !r.scope_module_id,
    );
    const isMod = Boolean(moduleId && r.scope_module_id === moduleId);
    if (r.role === "ADMIN" || r.role === "ORGANIZER") {
      return isGlobal || isFest;
    }
    if (r.role === "SCORER") {
      return isGlobal || isFest || isMod;
    }
    if (r.role === "MEMBER_MANAGER") {
      return isGlobal;
    }
    return false;
  });
}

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
  festivalId,
  category,
  people,
  eventStartDate,
  also,
  importHref,
  matchesHref,
  peopleHref,
  frozen: listsFrozen = false,
  showStaffNotes = true,
  onChanged,
}: {
  eventSlug: string;
  festivalId?: string;
  category: EventCategory;
  people: EntryPerson[];
  eventStartDate: string | null;
  /** By the id of the member. */
  also?: ReadonlyMap<string, AlsoPlays>;
  /** Only for whoever may bring in lists. */
  importHref?: string;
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
  const tManager = useTranslations("eventManager");
  const tListBuilder = useTranslations("listBuilder");
  const tRegExcel = useTranslations("registrationExcel");
  const tSchedule = useTranslations("schedule");
  const tLifecycle = useTranslations("lifecycle");
  const locale = useLocale();
  const { session, isLoading: authLoading } = useAuth();
  const { isOnline, syncNow, refreshLocalState } = useSync();
  const canManageNotes =
    showStaffNotes && canManageNotesForSession(session, festivalId, category.module_id);
  // The same people may enter others (can_enter_people in the API); the rest only read the list.
  const frozen = listsFrozen || !canManageNotesForSession(session, festivalId, category.module_id);

  const [detail, setDetail] = useState<CategoryDetail | null>(null);
  const [localRegs, setLocalRegs] = useState<StaffRegistrationRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [adding, setAdding] = useState(false);
  const [all, setAll] = useState(false);
  const [enterManyOpen, setEnterManyOpen] = useState(false);
  const [pairOpen, setPairOpen] = useState(false);
  const [selectedUnpaired, setSelectedUnpaired] = useState<string[]>([]);
  const [combining, setCombining] = useState(false);
  const [guestName, setGuestName] = useState("");
  const [guestNotes, setGuestNotes] = useState("");
  const [addingGuest, setAddingGuest] = useState(false);
  const [editingNotesReg, setEditingNotesReg] = useState<StaffRegistrationRecord | null>(null);
  const [editingNotesValue, setEditingNotesValue] = useState("");
  const [savingNotes, setSavingNotes] = useState(false);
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
    const cleanNotes = canManageNotes ? guestNotes.trim().slice(0, 500) : "";
    setAddingGuest(true);
    setError(null);
    setNotice(null);
    setSameGenderWarning(false);

    if (entryType === "SOLO") {
      try {
        const guestMemberId = generateUuidV4();
        const regId = generateUuidV4();
        const memberQueued = await enqueueMemberMutation({
          entityId: guestMemberId,
          baseVersion: 0,
          payload: { full_name: clean, is_guest_profile: true },
          localRecord: {
            id: guestMemberId,
            full_name: clean,
            is_guest_profile: true,
            scope: "guest",
            version: 0,
          },
          summary: clean,
        });
        const queued = await enqueueRegistrationMutation({
          entityId: regId,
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
            status: "CHECKED_IN",
            version: 0,
            ...(cleanNotes ? { notes: cleanNotes } : {}),
          } as StaffRegistrationRecord,
          summary: `${clean} (${listName})`,
        });
        await refreshLocalState();
        setGuestName("");
        setGuestNotes("");
        if (isOnline) {
          await syncNow();
          const [remainingMember, remainingItem] = await Promise.all([
            localDb.sync_outbox.get(memberQueued.mutation_id).catch(() => undefined),
            localDb.sync_outbox.get(queued.mutation_id).catch(() => undefined),
          ]);
          if (
            remainingItem?.status === "REJECTED" ||
            remainingMember?.status === "REJECTED"
          ) {
            setError(t("addError"));
          } else if (remainingItem || remainingMember) {
            setNotice(tLifecycle("queuedOffline"));
          } else {
            setNotice(t("guestAddedSynced", { name: clean }));
          }
        } else {
          setNotice(t("guestAddedOffline", { name: clean }));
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

  const handleSaveNotes = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingNotesReg || !canManageNotes) return;
    setSavingNotes(true);
    setError(null);
    setNotice(null);
    const nextNotes = editingNotesValue.trim().slice(0, 500);
    const nowIso = new Date().toISOString();
    const nextLocal: StaffRegistrationRecord = {
      ...editingNotesReg,
      notes: nextNotes,
      updated_at: nowIso,
    };
    try {
      const queued = await enqueueRegistrationMutation({
        entityId: editingNotesReg.id,
        baseVersion: editingNotesReg.version ?? 0,
        payload: {
          category_id: category.id,
          notes: nextNotes,
        },
        localRecord: nextLocal,
        summary: `${editingNotesReg.display_name} (${listName})`,
      });
      setLocalRegs((prev) => {
        const idx = prev.findIndex((r) => r.id === nextLocal.id);
        if (idx >= 0) {
          const copy = [...prev];
          copy[idx] = nextLocal;
          return copy;
        }
        return [...prev, nextLocal];
      });
      await refreshLocalState();
      setEditingNotesReg(null);
      setEditingNotesValue("");
      if (isOnline) {
        await syncNow();
        const remainingItem = await localDb.sync_outbox
          .get(queued.mutation_id)
          .catch(() => undefined);
        if (remainingItem?.status === "REJECTED") {
          setError(tManager("saveError"));
        } else if (remainingItem) {
          setNotice(tLifecycle("queuedOffline"));
        } else {
          setNotice(tManager("saved"));
        }
        await refreshAll();
      } else {
        setNotice(tLifecycle("queuedOffline"));
        await onChanged?.();
      }
    } catch {
      setError(tManager("saveError"));
    } finally {
      setSavingNotes(false);
    }
  };

  useEffect(() => {
    if (!editingNotesReg) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !savingNotes) setEditingNotesReg(null);
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [editingNotesReg, savingNotes]);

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
      const res = await downloadRegistrationsExcel(eventSlug, "public", category.id);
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
        {/* The names of the columns, on a computer. */}
        <div aria-hidden="true" className={cn(ROW, "hidden border-b border-border pb-1 font-semibold text-muted-foreground lg:grid")}>
          <span className="pl-9">{tGame("col.name")}</span>
          <span>{tGame("col.village")}</span>
          <span>{also ? tGame("col.also") : ""}</span>
          <span>{tGame("col.check")}</span>
          <span />
        </div>
        <ul className="!mt-0 divide-y divide-border border-b border-border">
          {registrations.slice(0, all ? undefined : FIRST).map((reg, index) => {
            const about = reg.member_id ? also?.get(reg.member_id) : undefined;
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
                    {index + 1}.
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
                    {reg.village_unit && (
                      <p className="break-words text-muted-foreground lg:hidden">{reg.village_unit}</p>
                    )}
                    {about?.also && <p className="break-words text-muted-foreground lg:hidden">{tGame("alsoPlays", { what: about.also })}</p>}
                    {reg.team_members && reg.team_members.length > 0 && (
                      <p className="break-words text-muted-foreground">
                        {reg.team_members.map((tm) => tm.display_name).join(" · ")}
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
                <span className="hidden min-w-0 break-words text-muted-foreground lg:block">{reg.village_unit}</span>
                <span className="hidden min-w-0 break-words text-muted-foreground lg:block">{about?.also}</span>
                <div className="col-span-2 flex flex-wrap gap-1.5 pl-9 empty:hidden lg:col-span-1 lg:pl-0 lg:empty:block">
                  {reg.needs_partner && <Mark mood="warn">{t(isTeamType(entryType) ? "lookingForTeam" : "lookingForPartner")}</Mark>}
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
                      aria-label={`${tRegExcel("notesLabel")} — ${reg.display_name}`}
                      onClick={() => {
                        setEditingNotesReg(reg);
                        setEditingNotesValue(reg.notes ?? "");
                      }}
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
        {!all && registrations.length > FIRST && (
          <Do onClick={() => setAll(true)} className="w-full">
            {tGame("showAll", { count: registrations.length })}
          </Do>
        )}
        </>
      )}

      {/* Staff-only edit notes dialog */}
      {canManageNotes && editingNotesReg && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center"
          role="dialog"
          aria-modal="true"
          aria-labelledby="edit-reg-notes-title"
          onClick={() => {
            if (!savingNotes) setEditingNotesReg(null);
          }}
        >
          <form
            onSubmit={(e) => void handleSaveNotes(e)}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md space-y-4 rounded-xl bg-card p-5 shadow-xl"
          >
            <div className="space-y-1">
              <h4 id="edit-reg-notes-title" className="font-heading text-lg font-bold">
                {tRegExcel("notesLabel")}
              </h4>
              <p className="text-base font-semibold text-foreground">
                {editingNotesReg.display_name}
              </p>
              <p className="text-base text-muted-foreground">{tRegExcel("notesHint")}</p>
            </div>
            <textarea
              value={editingNotesValue}
              onChange={(e) => setEditingNotesValue(e.target.value)}
              maxLength={500}
              rows={3}
              placeholder={tRegExcel("notesPlaceholder")}
              aria-label={tRegExcel("notesLabel")}
              className="min-h-24 w-full rounded-lg border border-border bg-background px-3 py-2 text-base"
            />
            <div className="flex gap-2">
              <button
                type="submit"
                disabled={savingNotes}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-[10px] bg-foreground px-4 text-base font-bold text-background disabled:opacity-50"
              >
                {tSchedule("save")}
              </button>
              <button
                type="button"
                disabled={savingNotes}
                onClick={() => setEditingNotesReg(null)}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg border border-border px-4 text-base font-semibold"
              >
                {t("cancel")}
              </button>
            </div>
          </form>
        </div>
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
