"use client";

import type {
  AuthSession,
  CategoryDetail,
  EventCategory,
  EventRegistrationPublic,
} from "@moc-community/api-client";
import { FileSpreadsheet, GitBranch, Lock, Pencil, Plus, Trash2, Upload, UserPlus, Users } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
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
import { mediaPath } from "@/lib/site/shared";

type RegistrationWarning = { code: string; genders?: string[] };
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

/**
 * Spec 022 US2: unified participant list for one game list — the single source of truth for brackets.
 * Supports Singles (bulk tick, walk-in, Excel import link), Doubles (PairEntrySheet), Teams (team entry link),
 * locked-bracket deletion guard (Unlock draw or Mark walkover), and one-tap Build bracket from list.
 */
export function CategoryListPanel({
  eventSlug,
  festivalId,
  category,
  people,
  eventStartDate,
  isStageOnly = false,
  showStaffNotes = true,
  onChanged,
}: {
  eventSlug: string;
  festivalId?: string;
  category: EventCategory;
  people: EntryPerson[];
  eventStartDate: string | null;
  isStageOnly?: boolean;
  showStaffNotes?: boolean;
  onChanged?: () => void | Promise<void>;
}) {
  const t = useTranslations("eventLists");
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

  const [detail, setDetail] = useState<CategoryDetail | null>(null);
  const [localRegs, setLocalRegs] = useState<StaffRegistrationRecord[]>([]);
  const [loading, setLoading] = useState(true);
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
  const [paymentGuard, setPaymentGuard] = useState<LocalRegistrationRecord | null>(null);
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
      setError(res.error || t("combineFailed"));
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
      setError(res.error || t("addError"));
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

  const handleRemove = async (reg: LocalRegistrationRecord, confirmPayment = false) => {
    setConfirmRemove(null);
    setPaymentGuard(null);
    setBusy(true);
    setError(null);
    setNotice(null);
    const res = await deleteRegistration(reg.id, { confirmPayment });
    setBusy(false);
    if (res.status === 409) {
      const code = String(res.errorBody?.code ?? res.data?.code ?? "");
      if (code === "payment_exists") {
        setPaymentGuard(reg);
        return;
      }
      setLockedGuard({
        reg: reg as unknown as EventRegistrationPublic,
        matchIds: res.data?.match_ids ?? [],
      });
      return;
    }
    if (!res.ok) {
      setError(res.error || t("removeError"));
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
      setError(res.error || t("unlockFailed"));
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
    <div className="space-y-4 rounded-2xl border border-border bg-card p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="font-heading text-lg font-bold">{listName}</h3>
          <p className="text-base text-muted-foreground">
            {t("entryCount", { count: registrations.length })}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={exporting}
            onClick={() => void handleExportGroupExcel()}
            className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-background px-4 text-sm font-semibold hover:border-primary disabled:opacity-60"
          >
            <FileSpreadsheet className="h-4 w-4 shrink-0" aria-hidden="true" />
            {exporting ? tManager("exportGroupExcelDownloading") : tManager("exportGroupExcel")}
          </button>
          {!isStageOnly && (
            <Link
              href={`/work/draw/${category.id}?event=${encodeURIComponent(eventSlug)}`}
              className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-bold text-primary-foreground hover:opacity-95"
            >
              <GitBranch className="h-4 w-4" />
              {registrations.length > 0 && (category.matches_count ?? 0) > 0
                ? t("openBracket")
                : t("buildBracket")}
            </Link>
          )}
        </div>
      </div>

      {/* Add controls tailored to Singles / Doubles / Teams */}
      <div className="flex flex-wrap gap-2">
        {entryType === "SOLO" && (
          <>
            <button
              type="button"
              onClick={() => setEnterManyOpen(true)}
              className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-primary bg-primary/10 px-4 text-sm font-bold text-primary"
            >
              <UserPlus className="h-4 w-4" />
              {t("pickPeople")}
            </button>
            <Link
              href={`/work/members/import?event=${encodeURIComponent(eventSlug)}`}
              className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-background px-4 text-sm font-semibold hover:border-primary"
            >
              <Upload className="h-4 w-4" />
              {t("importExcel")}
            </Link>
          </>
        )}

        {entryType === "DOUBLES" && (
          <button
            type="button"
            onClick={() => setPairOpen(true)}
            className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-primary bg-primary/10 px-4 text-sm font-bold text-primary"
          >
            <Users className="h-4 w-4" />
            {t("addPair")}
          </button>
        )}

        {entryType === "TEAM" && (
          <Link
            href={`/work/teams/enter/${category.id}`}
            className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-primary bg-primary/10 px-4 text-sm font-bold text-primary"
          >
            <Users className="h-4 w-4" />
            {t("enterTeam")}
          </Link>
        )}
      </div>

      {(entryType === "SOLO" || entryType === "GROUP") && (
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
              className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-bold text-primary-foreground disabled:opacity-50"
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

      {isTeamType(entryType) && unpaired.length > 0 && (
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

      {entryType === "DOUBLES" && unpaired.length > 0 && (
        <div className="space-y-3 rounded-xl border border-amber-300 bg-amber-50/70 p-4 dark:bg-amber-950/30">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-base font-semibold text-amber-950 dark:text-amber-100">
              {t("unpairedWarning", { count: unpaired.length })}
            </p>
            <button
              type="button"
              disabled={combining || selectedUnpaired.length !== 2}
              onClick={() => void handleCombinePair()}
              className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground disabled:opacity-50"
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
                      ? "border-primary bg-primary text-primary-foreground"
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
        <div className="h-24 animate-pulse rounded-xl bg-muted" />
      ) : registrations.length === 0 ? (
        <p className="rounded-xl border border-dashed border-border p-5 text-center text-base text-muted-foreground">
          {t("emptyList")}
        </p>
      ) : (
        <ul className="divide-y divide-border rounded-xl border border-border bg-background">
          {registrations.map((reg, index) => {
            const avatar = mediaPath(reg.avatar_url);
            const partnerAvatars = (reg.team_members ?? [])
              .map((tm) => ({ name: tm.display_name, url: mediaPath(tm.avatar_url) }))
              .filter((p) => Boolean(p.url));
            return (
              <li
                key={reg.id}
                className="flex min-h-14 items-center justify-between gap-3 px-3 py-2"
              >
                <div className="flex min-w-0 items-center gap-3">
                  <span className="w-6 shrink-0 text-right text-sm font-bold text-muted-foreground tabular-nums">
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
                    <p className="truncate text-base font-semibold">{reg.display_name}</p>
                    {reg.village_unit && (
                      <p className="truncate text-sm text-muted-foreground">{reg.village_unit}</p>
                    )}
                    {reg.needs_partner && (
                      <span className="mt-0.5 inline-flex rounded-full bg-amber-100 px-2 py-0.5 text-sm font-semibold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                        {t(isTeamType(entryType) ? "lookingForTeam" : "lookingForPartner")}
                      </span>
                    )}
                    {reg.team_members && reg.team_members.length > 0 && (
                      <p className="truncate text-sm text-muted-foreground">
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
                <div className="flex shrink-0 items-center gap-1.5">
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
                  <button
                    type="button"
                    disabled={busy}
                    aria-label={t("removePerson", { name: reg.display_name })}
                    onClick={() => setConfirmRemove(reg)}
                    className="inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-lg border border-border text-muted-foreground hover:border-destructive hover:text-destructive"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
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
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground disabled:opacity-50"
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

      {/* Payment exists warning modal (Spec 028 FR-002) */}
      {paymentGuard && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md space-y-4 rounded-xl bg-card p-5 shadow-xl">
            <div className="space-y-1.5">
              <h4 className="text-base font-bold">{t("paymentGuardTitle")}</h4>
              <p className="text-base text-muted-foreground">
                {t("paymentGuardBody", { name: paymentGuard.display_name })}
              </p>
            </div>
            <div className="flex flex-col gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleRemove(paymentGuard, true)}
                className="inline-flex min-h-12 w-full items-center justify-center rounded-lg bg-destructive px-4 text-base font-bold text-white"
              >
                {t("paymentGuardConfirm")}
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => setPaymentGuard(null)}
                className="inline-flex min-h-12 w-full items-center justify-center rounded-lg border border-border px-4 text-base font-semibold"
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
                <p className="text-sm text-muted-foreground">
                  {t("lockedBody", { name: lockedGuard.reg.display_name })}
                </p>
              </div>
            </div>
            <div className="flex flex-col gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleUnlockDraw()}
                className="inline-flex min-h-12 w-full items-center justify-center rounded-lg bg-primary px-4 font-bold text-primary-foreground"
              >
                {t("unlockDraw")}
              </button>
              <Link
                href={`/work/events/${eventSlug}?tab=brackets`}
                onClick={() => setLockedGuard(null)}
                className="inline-flex min-h-12 w-full items-center justify-center rounded-lg border border-border px-4 font-semibold"
              >
                {t("markWalkover")}
              </Link>
              <button
                type="button"
                onClick={() => setLockedGuard(null)}
                className="inline-flex min-h-12 w-full items-center justify-center rounded-lg px-4 text-sm font-semibold text-muted-foreground"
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
