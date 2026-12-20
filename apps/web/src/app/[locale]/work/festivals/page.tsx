"use client";

import {
  apiFetch,
  type AdminMemberProfile,
  type PerformanceEntry,
} from "@moc-community/api-client";
import {
  ArrowLeft,
  CheckCircle2,
  GitBranch,
  Globe,
  Lock,
  Plus,
  Swords,
  UserCheck,
  Users,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { CulturalLineupManager } from "@/components/domain/CulturalLineupManager";
import { CulturalResultsPanel } from "@/components/domain/CulturalResultsPanel";
import { FestivalSiteControls } from "@/components/domain/event-site/festival-site-controls";
import { groupFit } from "@/lib/entries";
import { EntrySettings } from "@/components/domain/events/entry-settings";
import { EventTypePicker } from "@/components/domain/events/event-type-picker";
import { GroupRulePicker } from "@/components/domain/events/group-rule-picker";
import { EnterManySheet } from "@/components/domain/events/enter-many-sheet";
import { useSync } from "@/components/domain/sync-provider";
import { Link } from "@/i18n/routing";
import {
  createCategoryRegistration,
  createEventCategory,
  createFestival,
  createFestivalModule,
  createManualMatch,
  deleteMatch,
  drawAction,
  deleteModule,
  fetchCategoryDetail,
  fetchFestivalDetail,
  fetchFestivals,
  fetchLibrary,
  updateCategory,
  updateFestival,
  updateModule,
  updateRegistration,
} from "@/lib/events/api";
import {
  parseRubricConfig,
  type JudgeRubricCriterion,
} from "@/lib/events/templates";
import type { ActivityType } from "@/lib/library";
import {
  localDb,
  type LocalCategoryRecord,
  type LocalFestivalRecord,
  type LocalMatchRecord,
  type LocalModuleRecord,
  type LocalRegistrationRecord,
} from "@/lib/offline/db";
import { enqueueRegistrationMutation, generateUuidV4 } from "@/lib/offline/sync-client";
import { manageScope } from "@/lib/roles";
import { choose, existingGame, readPick, writePick } from "@/lib/work-pick";
import { pickField } from "@/lib/pick";
import { BilingualField, hasOneOfTwo } from "@/components/domain/bilingual-field";

export default function WorkspaceFestivalsPage() {
  const t = useTranslations("workFestivals");
  const tCultural = useTranslations("cultural");
  const tBi = useTranslations("bilingual");
  const tDraw = useTranslations("draw");
  const tTeams = useTranslations("teams");
  const tJoin = useTranslations("join");
  const locale = useLocale();
  const { session } = useAuth();
  const { isOnline, syncNow, refreshLocalState } = useSync();

  const [festivals, setFestivals] = useState<LocalFestivalRecord[]>([]);
  const [selectedSlug, setSelectedSlug] = useState<string>("");
  const [modules, setModules] = useState<LocalModuleRecord[]>([]);
  // Spec 011: activities come from the library.
  const [library, setLibrary] = useState<ActivityType[]>([]);
  useEffect(() => {
    void fetchLibrary<ActivityType>("activities").then((res) => {
      if (res.ok && res.data) setLibrary(res.data);
    });
  }, []);
  const [selectedModuleId, setSelectedModuleId] = useState<string>("");
  const [categories, setCategories] = useState<LocalCategoryRecord[]>([]);
  const [selectedCategoryId, setSelectedCategoryId] = useState<string>("");
  const [registrations, setRegistrations] = useState<LocalRegistrationRecord[]>([]);
  const [matches, setMatches] = useState<LocalMatchRecord[]>([]);
  const [performances, setPerformances] = useState<PerformanceEntry[]>([]);
  const [membersPool, setMembersPool] = useState<AdminMemberProfile[]>([]);
  const [enterManyOpen, setEnterManyOpen] = useState(false);
  const [confirmDeleteGame, setConfirmDeleteGame] = useState(false);
  const [confirmDeleteMatch, setConfirmDeleteMatch] = useState("");
  // Spec 021: come back to the same event, game and group after a reload.
  const saved = useRef<ReturnType<typeof readPick> | null>(null);
  const savedPick = () => (saved.current ??= readPick());

  // Forms
  const [newFestTitle, setNewFestTitle] = useState("");
  const [newFestTitleHi, setNewFestTitleHi] = useState("");
  const [newFestVenue, setNewFestVenue] = useState("");
  const [newFestVenueHi, setNewFestVenueHi] = useState("");
  const [newFestStart, setNewFestStart] = useState("");
  const [newFestEnd, setNewFestEnd] = useState("");
  const [customGameName, setCustomGameName] = useState("");
  const [customGameNameHi, setCustomGameNameHi] = useState("");
  const [modName, setModName] = useState("");
  const [modNameHi, setModNameHi] = useState("");
  const [modRules, setModRules] = useState("");
  const [modRulesHi, setModRulesHi] = useState("");
  const [catName, setCatName] = useState("");
  const [catNameHi, setCatNameHi] = useState("");
  const [customScoreUnit, setCustomScoreUnit] = useState("Points");
  const [newCatName, setNewCatName] = useState("");
  const [newCatNameHi, setNewCatNameHi] = useState("");
  const [newCatEntry, setNewCatEntry] = useState("SOLO");
  const [newCatFormat, setNewCatFormat] = useState("KNOCKOUT");

  // Registration & Manual Match controls
  const [regMemberId, setRegMemberId] = useState("");
  const [regTeamName, setRegTeamName] = useState("");
  const [regSeed, setRegSeed] = useState("");
  const [confirmReplaceNeeded, setConfirmReplaceNeeded] = useState(false);
  const [manualSideA, setManualSideA] = useState("");
  const [manualSideB, setManualSideB] = useState("");
  const [manualRound, setManualRound] = useState("Round 1");
  const [manualCourt, setManualCourt] = useState("");

  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editingConfig, setEditingConfig] = useState<Record<string, unknown>>({});
  const [savingConfig, setSavingConfig] = useState(false);

  // Spec 019 Part D: an Organizer limited to some events sees only those, and cannot create events.
  const scope = manageScope(session?.profile?.roles);
  const scopeKey = scope.all ? "all" : scope.eventIds.join(",");

  const loadFestivals = useCallback(async () => {
    const res = await fetchFestivals(true);
    if (res.ok && res.data) {
      let list = res.data as unknown as LocalFestivalRecord[];
      if (scopeKey !== "all" && scopeKey) {
        const allowed = scopeKey.split(",");
        list = list.filter((f) => allowed.includes(f.id));
      }
      setFestivals(list);
      if (list[0]) {
        const current = list.find((f) => (f as unknown as { is_current?: boolean }).is_current);
        // Spec 011 Part D: the event dashboard opens this page with ?event=<slug>.
        const asked = new URLSearchParams(window.location.search).get("event") ?? undefined;
        setSelectedSlug((prev) =>
          choose(
            list.map((f) => f.slug),
            prev,
            asked && list.some((f) => f.slug === asked) ? asked : savedPick().event,
            (current ?? list[0]).slug,
          ),
        );
      }
    }
  }, [scopeKey]);

  const loadFestivalTree = useCallback(async (slug: string) => {
    if (!slug) return;
    const res = await fetchFestivalDetail(slug);
    if (res.ok && res.data) {
      const mods = (res.data.modules ?? []) as unknown as LocalModuleRecord[];
      setModules(mods);
      if (mods[0]) {
        setSelectedModuleId((prev) =>
          choose(
            mods.map((m) => m.id),
            prev,
            savedPick().game,
            mods[0].id,
          ),
        );
      } else {
        setSelectedModuleId("");
        setCategories([]);
        setSelectedCategoryId("");
      }
    }
  }, []);

  const loadCategory = useCallback(async (catId: string) => {
    if (!catId) return;
    const res = await fetchCategoryDetail(catId);
    if (res.ok && res.data) {
      setRegistrations((res.data.registrations ?? []) as unknown as LocalRegistrationRecord[]);
      setMatches((res.data.matches ?? []) as unknown as LocalMatchRecord[]);
      setPerformances((res.data.performances ?? []) as PerformanceEntry[]);
    }
  }, []);

  useEffect(() => {
    if (!session?.has_workspace_access) return;
    void loadFestivals();
    void apiFetch<AdminMemberProfile[]>("/api/v1/admin/members/").then((r) => {
      if (r.ok && r.data) setMembersPool(r.data);
    });
  }, [session?.has_workspace_access, loadFestivals]);

  useEffect(() => {
    if (selectedSlug) void loadFestivalTree(selectedSlug);
  }, [selectedSlug, loadFestivalTree]);

  useEffect(() => {
    const mod = modules.find((m) => m.id === selectedModuleId);
    setEditingConfig({ ...(mod?.template_config ?? {}) });
    const cats = ((mod as unknown as { categories?: LocalCategoryRecord[] })?.categories ?? []);
    setCategories(cats);
    if (cats[0]) {
      setSelectedCategoryId((prev) =>
        choose(
          cats.map((c) => c.id),
          prev,
          savedPick().group,
          cats[0].id,
        ),
      );
    } else {
      setSelectedCategoryId("");
      setRegistrations([]);
      setMatches([]);
    }
  }, [selectedModuleId, modules]);

  useEffect(() => {
    if (selectedCategoryId) void loadCategory(selectedCategoryId);
  }, [selectedCategoryId, loadCategory]);

  useEffect(() => {
    if (!selectedSlug) return;
    const pick = { event: selectedSlug, game: selectedModuleId, group: selectedCategoryId };
    saved.current = pick;
    writePick(pick);
    setConfirmDeleteGame(false);
  }, [selectedSlug, selectedModuleId, selectedCategoryId]);

  const activeFestival = festivals.find((f) => f.slug === selectedSlug) ?? null;
  const activeModule = modules.find((m) => m.id === selectedModuleId) ?? null;
  const activeCategory = categories.find((c) => c.id === selectedCategoryId) ?? null;
  // Spec 011: staff may enter someone who does not fit the group; they are only warned.
  const regMember = membersPool.find((m) => m.id === regMemberId) ?? null;
  const regMisfit =
    regMember && activeCategory?.entry_type === "SOLO"
      ? groupFit(regMember, activeCategory).problems
      : [];
  const enteredIds = useMemo(
    () => new Set(registrations.map((r) => r.member_id).filter((id): id is string => Boolean(id))),
    [registrations],
  );

  // Spec 020: the names editors follow the selected game and group.
  useEffect(() => {
    setModName(activeModule?.name ?? "");
    setModNameHi(activeModule?.name_hi ?? "");
    setModRules(activeModule?.rules_summary ?? "");
    setModRulesHi(activeModule?.rules_summary_hi ?? "");
  }, [
    activeModule?.id,
    activeModule?.name,
    activeModule?.name_hi,
    activeModule?.rules_summary,
    activeModule?.rules_summary_hi,
  ]);
  useEffect(() => {
    setCatName(activeCategory?.name ?? "");
    setCatNameHi(activeCategory?.name_hi ?? "");
  }, [activeCategory?.id, activeCategory?.name, activeCategory?.name_hi]);

  const handleSaveModuleNames = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeModule || !activeFestival) return;
    if (!hasOneOfTwo(modName, modNameHi)) {
      notify(null, tBi("needOne"));
      return;
    }
    const res = await updateModule(activeModule.id, {
      name: modName.trim(),
      name_hi: modNameHi.trim(),
      rules_summary: modRules.trim(),
      rules_summary_hi: modRulesHi.trim(),
    });
    if (res.ok) {
      await loadFestivalTree(activeFestival.slug);
      notify(t("namesSaved"));
    } else {
      notify(null, res.error);
    }
  };

  const handleSaveCategoryNames = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeCategory || !activeFestival) return;
    if (!hasOneOfTwo(catName, catNameHi)) {
      notify(null, tBi("needOne"));
      return;
    }
    const res = await updateCategory(activeCategory.id, {
      name: catName.trim(),
      name_hi: catNameHi.trim(),
    });
    if (res.ok) {
      await loadFestivalTree(activeFestival.slug);
      notify(t("namesSaved"));
    } else {
      notify(null, res.error);
    }
  };

  const handleSaveModuleConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeModule || !activeFestival) return;
    setSavingConfig(true);
    const res = await updateModule(activeModule.id, { template_config: editingConfig });
    setSavingConfig(false);
    if (res.ok) {
      await loadFestivalTree(activeFestival.slug);
      notify(t("moduleConfigSaved"));
    } else {
      notify(null, res.error);
    }
  };

  const notify = (msg: string | null, err: string | null = null) => {
    setBanner(msg);
    setError(err);
  };

  const handleCreateFestival = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!hasOneOfTwo(newFestTitle, newFestTitleHi)) {
      notify(null, tBi("needOne"));
      return;
    }
    if (newFestStart && newFestEnd && newFestEnd < newFestStart) {
      notify(null, t("endBeforeStart"));
      return;
    }
    const res = await createFestival({
      title: newFestTitle.trim(),
      title_hi: newFestTitleHi.trim(),
      venue: newFestVenue.trim(),
      venue_hi: newFestVenueHi.trim(),
      start_date: newFestStart || null,
      end_date: newFestEnd || null,
      status: "OPEN_FOR_REGISTRATION",
      is_published: false,
    });
    if (!res.ok || !res.data) {
      notify(null, res.error || "Failed to create festival");
      return;
    }
    setNewFestTitle("");
    setNewFestTitleHi("");
    setNewFestVenue("");
    setNewFestVenueHi("");
    setNewFestStart("");
    setNewFestEnd("");
    await loadFestivals();
    setSelectedSlug(res.data.slug ?? "");
    notify(t("festivalCreated"));
  };

  const handleTogglePublish = async () => {
    if (!activeFestival) return;
    const res = await updateFestival(activeFestival.slug, {
      is_published: !activeFestival.is_published,
      status: !activeFestival.is_published ? "LIVE" : activeFestival.status,
    });
    if (res.ok) {
      await loadFestivals();
      notify(t("festivalUpdated"));
    } else {
      notify(null, res.error);
    }
  };

  const handleAddPresetModule = async (activity: ActivityType) => {
    const presetKey = activity.slug;
    const presetName = activity.name ?? "";
    if (!activeFestival) return;
    const already = existingGame(
      modules as unknown as Array<{ id: string; name?: string; slug?: string }>,
      presetKey,
      presetName,
    );
    if (already) {
      setSelectedModuleId(already.id);
      notify(t("gameAlreadyAdded", { name: presetName }));
      return;
    }
    const res = await createFestivalModule(activeFestival.slug, { activity_type_id: activity.id });
    if (res.ok && res.data) {
      await loadFestivalTree(activeFestival.slug);
      setSelectedModuleId(res.data.id);
      notify(t("moduleAdded"));
    } else {
      notify(null, res.error);
    }
  };

  const handleDeleteGame = async () => {
    if (!activeModule || !activeFestival) return;
    const name = pickField(locale, activeModule, "name");
    const res = await deleteModule(activeModule.id);
    setConfirmDeleteGame(false);
    if (res.ok) {
      setSelectedModuleId("");
      setSelectedCategoryId("");
      await loadFestivalTree(activeFestival.slug);
      notify(t("gameDeleted", { name }));
    } else {
      notify(null, res.status === 409 ? t("gamePlayed", { name }) : res.error);
    }
  };

  // Spec 021: hand-added matches that have not started can be deleted; drawn brackets are drawn again instead.
  const fedMatchIds = useMemo(
    () => new Set(matches.map((m) => m.next_match_id).filter((id): id is string => Boolean(id))),
    [matches],
  );
  const canDeleteMatch = (m: LocalMatchRecord) =>
    (m.status === "SCHEDULED" || m.status === "CANCELLED") &&
    !m.next_match_id &&
    !fedMatchIds.has(m.id);

  const handleDeleteMatch = async (matchId: string) => {
    setConfirmDeleteMatch("");
    const res = await deleteMatch(matchId);
    if (res.ok) {
      if (activeCategory) await loadCategory(activeCategory.id);
      notify(t("matchDeleted"));
    } else {
      notify(null, res.status === 409 ? t("matchCantDelete") : res.error);
    }
  };

  const handleAddCustomModule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeFestival) return;
    if (!hasOneOfTwo(customGameName, customGameNameHi)) {
      notify(null, tBi("needOne"));
      return;
    }
    const res = await createFestivalModule(activeFestival.slug, {
      name: customGameName.trim(),
      name_hi: customGameNameHi.trim(),
      kind: "GAME",
      template_type: "GENERIC_SCORE",
      template_config: {
        score_unit: customScoreUnit.trim() || "Points",
        higher_is_better: true,
        allow_draw: true,
      },
    });
    if (res.ok && res.data) {
      setCustomGameName("");
      setCustomGameNameHi("");
      await loadFestivalTree(activeFestival.slug);
      setSelectedModuleId(res.data.id);
      notify(t("moduleAdded"));
    } else {
      notify(null, res.error);
    }
  };

  const handleCreateCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedModuleId || !activeFestival) return;
    if (!hasOneOfTwo(newCatName, newCatNameHi)) {
      notify(null, tBi("needOne"));
      return;
    }
    const res = await createEventCategory(selectedModuleId, {
      name: newCatName.trim(),
      name_hi: newCatNameHi.trim(),
      entry_type: newCatEntry,
      format: newCatFormat,
      registration_open: true,
    });
    if (res.ok && res.data) {
      setNewCatName("");
      setNewCatNameHi("");
      await loadFestivalTree(activeFestival.slug);
      setSelectedCategoryId(res.data.id);
      notify(t("categoryCreated"));
    } else {
      notify(null, res.error);
    }
  };

  const handleAddRegistration = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeCategory) return;

    if (activeCategory.entry_type === "SOLO" && !regMemberId) return;
    if (activeCategory.entry_type !== "SOLO" && !regTeamName.trim()) return;

    if (!isOnline && activeCategory.entry_type === "SOLO") {
      const regId = generateUuidV4();
      const member = membersPool.find((m) => m.id === regMemberId);
      const localRecord: LocalRegistrationRecord = {
        id: regId,
        category_id: activeCategory.id,
        member_id: regMemberId,
        display_name: member?.full_name || "Walk-in Guest",
        age_group: member?.age_group || "",
        status: "CHECKED_IN",
        seed_number: regSeed ? Number(regSeed) : null,
        version: 0,
      };
      await enqueueRegistrationMutation({
        entityId: regId,
        baseVersion: 0,
        payload: {
          category_id: activeCategory.id,
          member_id: regMemberId,
          status: "CHECKED_IN",
          seed_number: regSeed ? Number(regSeed) : null,
        },
        localRecord,
        summary: `Check-in ${localRecord.display_name}`,
      });
      setRegistrations((prev) => [...prev, localRecord]);
      await refreshLocalState();
      notify(t("savedOfflineNotice"));
      return;
    }

    const res = await createCategoryRegistration(activeCategory.id, {
      member_id: activeCategory.entry_type === "SOLO" ? regMemberId : null,
      team_name: activeCategory.entry_type !== "SOLO" ? regTeamName.trim() : undefined,
      teammates:
        activeCategory.entry_type !== "SOLO" && regMemberId
          ? [{ member_id: regMemberId, role_label: "Captain" }]
          : [],
      seed_number: regSeed ? Number(regSeed) : null,
      status: "CHECKED_IN",
    });
    if (res.ok) {
      setRegTeamName("");
      setRegSeed("");
      await loadCategory(activeCategory.id);
      notify(t("registrationAdded"));
    } else {
      notify(null, res.error);
    }
  };

  const handleToggleCheckIn = async (reg: LocalRegistrationRecord) => {
    const nextStatus = reg.status === "CHECKED_IN" ? "REGISTERED" : "CHECKED_IN";
    if (!isOnline) {
      const updated = { ...reg, status: nextStatus };
      await enqueueRegistrationMutation({
        entityId: reg.id,
        baseVersion: reg.version ?? 1,
        payload: { status: nextStatus },
        localRecord: updated,
        summary: `${nextStatus}: ${reg.display_name}`,
      });
      setRegistrations((prev) => prev.map((r) => (r.id === reg.id ? updated : r)));
      await refreshLocalState();
      notify(t("savedOfflineNotice"));
      return;
    }
    const res = await updateRegistration(reg.id, { status: nextStatus });
    if (res.ok && activeCategory) {
      await loadCategory(activeCategory.id);
      void localDb.registrations.put(res.data as unknown as LocalRegistrationRecord).catch(() => {});
    } else {
      notify(null, res.error);
    }
  };

  // Spec 012 (FR-008): the plain template, filled by seeding and locked.
  const handleQuickDraw = async (confirmed: boolean) => {
    if (!activeCategory) return;
    if (!confirmed && matches.length > 0) {
      setConfirmReplaceNeeded(true);
      return;
    }
    setConfirmReplaceNeeded(false);
    const res = await drawAction(activeCategory.id, "quick");
    if (res.ok) {
      await loadCategory(activeCategory.id);
      if (isOnline) void syncNow();
      notify(t("quickDone"));
    } else {
      const key = `problem.${(res.error ?? "").trim()}`;
      notify(null, tDraw.has(key) ? tDraw(key) : res.error);
    }
  };

  const handleCreateManualMatch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeCategory || !manualSideA || !manualSideB) return;
    const res = await createManualMatch(activeCategory.id, {
      side_a_registration_id: manualSideA,
      side_b_registration_id: manualSideB,
      round_label: manualRound.trim() || "Match",
      court_or_table: manualCourt.trim(),
    });
    if (res.ok) {
      setManualCourt("");
      await loadCategory(activeCategory.id);
      notify(t("matchCreated"));
    } else {
      notify(null, res.error);
    }
  };

  if (!session?.has_workspace_access) {
    return (
      <div className="rounded-xl border border-border bg-card p-8 text-center text-sm text-muted-foreground">
        {t("accessRequired")}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <Link
        href="/work"
        className="inline-flex items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("backToWork")}
      </Link>

      <div>
        <h1 className="font-heading text-2xl font-extrabold">{t("title")}</h1>
        <p className="text-sm text-muted-foreground">{t("subtitle")}</p>
      </div>

      {banner && (
        <div className="rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-sm font-medium text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300">
          {banner}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-300 bg-rose-50 px-4 py-2.5 text-sm font-medium text-rose-700 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-300">
          {error}
        </div>
      )}

      {/* 1. Festival Selector & Create Form */}
      <div className="grid gap-4 lg:grid-cols-2">
        {scope.all && (
        <form
          onSubmit={handleCreateFestival}
          className="space-y-3 rounded-xl border border-border bg-card p-5"
        >
          <h2 className="font-heading text-base font-bold">{t("createFestivalTitle")}</h2>
          <BilingualField
            id="new-fest-title"
            label={t("eventNameLabel")}
            maxLength={160}
            en={newFestTitle}
            hi={newFestTitleHi}
            onEn={setNewFestTitle}
            onHi={setNewFestTitleHi}
          />
          <BilingualField
            id="new-fest-venue"
            label={t("venueLabel")}
            maxLength={200}
            en={newFestVenue}
            hi={newFestVenueHi}
            onEn={setNewFestVenue}
            onHi={setNewFestVenueHi}
          />
          <div className="grid gap-2 sm:grid-cols-2">
            <label className="space-y-1 text-xs font-medium text-muted-foreground">
              {t("startDateLabel")}
              <input
                type="date"
                value={newFestStart}
                onChange={(e) => setNewFestStart(e.target.value)}
                className="min-h-11 w-full rounded-lg border border-border bg-background px-3 text-sm text-foreground"
              />
            </label>
            <label className="space-y-1 text-xs font-medium text-muted-foreground">
              {t("endDateLabel")}
              <input
                type="date"
                min={newFestStart || undefined}
                value={newFestEnd}
                onChange={(e) => setNewFestEnd(e.target.value)}
                className="min-h-11 w-full rounded-lg border border-border bg-background px-3 text-sm text-foreground"
              />
            </label>
          </div>
          <button
            type="submit"
            className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground"
          >
            <Plus className="h-4 w-4" />
            {t("createFestivalBtn")}
          </button>
        </form>
        )}

        <div className="space-y-3 rounded-xl border border-border bg-card p-5">
          <h2 className="font-heading text-base font-bold">{t("selectFestivalTitle")}</h2>
          <select
            value={selectedSlug}
            onChange={(e) => setSelectedSlug(e.target.value)}
            className="min-h-11 w-full rounded-lg border border-border bg-background px-3 text-sm font-semibold"
          >
            <option value="">—</option>
            {festivals.map((f) => (
              <option key={f.id} value={f.slug}>
                {pickField(locale, f, "title")} ({f.is_published ? "Published" : "Draft"})
              </option>
            ))}
          </select>

          {activeFestival && (
            <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
              <button
                type="button"
                onClick={handleTogglePublish}
                className={`inline-flex min-h-11 items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold ${
                  activeFestival.is_published
                    ? "border border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300"
                    : "bg-primary text-primary-foreground"
                }`}
              >
                {activeFestival.is_published ? (
                  <>
                    <Globe className="h-4 w-4" />
                    {t("unpublishFestival")}
                  </>
                ) : (
                  <>
                    <Lock className="h-4 w-4" />
                    {t("publishFestival")}
                  </>
                )}
              </button>

              <Link
                href={`/events/${activeFestival.slug}`}
                className="text-sm font-semibold text-primary hover:underline"
              >
                {t("previewPublicPage")}
              </Link>
            </div>
          )}
          {activeFestival && (
            <EventTypePicker
              slug={activeFestival.slug}
              current={activeFestival.event_type?.slug ?? null}
              onSaved={async (message, err) => {
                await loadFestivals();
                notify(message, err ?? null);
              }}
            />
          )}
          {activeFestival && (
            <EntrySettings
              festival={activeFestival}
              onChanged={async (message, err) => {
                await loadFestivals();
                notify(message, err ?? null);
              }}
            />
          )}
          {activeFestival && (
            <FestivalSiteControls
              festival={activeFestival}
              onChanged={async (message, err) => {
                await loadFestivals();
                notify(message, err ?? null);
              }}
            />
          )}
        </div>
      </div>

      {/* 2. Modules (Presets + Custom Generic Score) */}
      {activeFestival && (
        <div className="space-y-4 rounded-xl border border-border bg-card p-5">
          <h2 className="font-heading text-lg font-bold">{t("modulesSectionTitle")}</h2>

          {modules.length > 0 && (
            <div className="space-y-1.5">
              <p className="text-sm font-semibold">{t("gamesInEvent")}</p>
              <div className="flex flex-wrap gap-2">
              {modules.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setSelectedModuleId(m.id)}
                  className={`min-h-10 rounded-lg px-4 text-sm font-semibold ${
                    m.id === selectedModuleId
                      ? "bg-primary text-primary-foreground"
                      : "border border-border bg-background text-foreground"
                  }`}
                >
                  {pickField(locale, m, "name")}
                </button>
              ))}
              </div>
            </div>
          )}

          <p className="border-t border-border pt-3 text-sm font-semibold">{t("addGameTitle")}</p>
          <div className="flex flex-wrap gap-2">
            {library.filter((a) => a.kind === "GAME").map((preset) => (
              <button
                key={preset.id}
                type="button"
                onClick={() => void handleAddPresetModule(preset)}
                className="inline-flex min-h-10 items-center gap-1.5 rounded-full border border-orange-300 bg-orange-50/70 px-3.5 text-xs font-bold text-orange-800 hover:bg-orange-100 dark:border-orange-800 dark:bg-orange-950/40 dark:text-orange-300"
              >
                <Plus className="h-3.5 w-3.5" />
                {pickField(locale, preset, "name")}
              </button>
            ))}
          </div>

          <div className="space-y-1.5 border-t border-border/60 pt-3">
            <p className="text-xs font-semibold text-indigo-700 dark:text-indigo-300">
              {tCultural("culturalModulesTitle")}
            </p>
            <div className="flex flex-wrap gap-2">
              {library.filter((a) => a.kind !== "GAME").map((cp) => (
                <button
                  key={cp.id}
                  type="button"
                  onClick={() => void handleAddPresetModule(cp)}
                  className="inline-flex min-h-10 items-center gap-1.5 rounded-full border border-indigo-300 bg-indigo-50/80 px-3.5 text-xs font-bold text-indigo-800 hover:bg-indigo-100 dark:border-indigo-800 dark:bg-indigo-950/50 dark:text-indigo-200"
                >
                  <Plus className="h-3.5 w-3.5" />
                  {pickField(locale, cp, "name")}
                </button>
              ))}
            </div>
          </div>

          <form onSubmit={handleAddCustomModule} className="flex flex-wrap items-end gap-2">
            <BilingualField
              id="custom-game-name"
              className="w-full"
              label={t("customGameLabel")}
              maxLength={120}
              en={customGameName}
              hi={customGameNameHi}
              onEn={setCustomGameName}
              onHi={setCustomGameNameHi}
            />
            <input
              type="text"
              placeholder={t("scoreUnitPlaceholder")}
              value={customScoreUnit}
              onChange={(e) => setCustomScoreUnit(e.target.value)}
              className="min-h-11 w-36 rounded-lg border border-border bg-background px-3 text-sm"
            />
            <button
              type="submit"
              className="min-h-11 rounded-lg border border-border bg-muted px-4 text-sm font-semibold hover:border-primary"
            >
              {t("addCustomGameBtn")}
            </button>
          </form>

          {activeModule && (
            <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border bg-background p-3 text-sm">
              {!confirmDeleteGame ? (
                <button
                  type="button"
                  onClick={() => setConfirmDeleteGame(true)}
                  className="min-h-11 rounded-lg border border-destructive/40 px-4 font-semibold text-destructive hover:bg-destructive/10"
                >
                  {t("deleteGame", { name: pickField(locale, activeModule, "name") })}
                </button>
              ) : (
                <>
                  <p className="w-full font-semibold">
                    {t("deleteGameConfirm", { name: pickField(locale, activeModule, "name") })}
                  </p>
                  <button
                    type="button"
                    onClick={() => void handleDeleteGame()}
                    className="min-h-11 rounded-lg bg-destructive px-4 font-semibold text-destructive-foreground"
                  >
                    {t("deleteGameYes")}
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmDeleteGame(false)}
                    className="min-h-11 rounded-lg border border-border px-4 font-semibold"
                  >
                    {t("deleteGameNo")}
                  </button>
                </>
              )}
            </div>
          )}

          {activeModule && (
            <form
              onSubmit={handleSaveModuleNames}
              className="space-y-3 rounded-lg border border-border bg-background p-4"
            >
              <div className="text-xs font-bold uppercase text-muted-foreground">
                {t("namesAndRulesTitle")}
              </div>
              <BilingualField
                id="module-name"
                label={t("gameNameLabel")}
                maxLength={120}
                en={modName}
                hi={modNameHi}
                onEn={setModName}
                onHi={setModNameHi}
              />
              <BilingualField
                id="module-rules"
                label={t("gameRulesLabel")}
                multiline
                en={modRules}
                hi={modRulesHi}
                onEn={setModRules}
                onHi={setModRulesHi}
              />
              <button
                type="submit"
                className="min-h-11 rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground"
              >
                {t("saveNamesBtn")}
              </button>
            </form>
          )}

          {activeModule && (
            <form
              onSubmit={handleSaveModuleConfig}
              className="space-y-3 rounded-lg border border-border bg-background p-4"
            >
              <div className="text-xs font-bold text-muted-foreground uppercase">
                {t("moduleRulesTitle", { name: pickField(locale, activeModule, "name") })} ({activeModule.template_type})
              </div>

              {activeModule.template_type === "SETS_POINTS" && (
                <div className="grid gap-3 sm:grid-cols-4">
                  <label className="text-xs font-semibold">
                    {t("cfgUnitLabel")}
                    <input
                      type="text"
                      value={String(editingConfig.unit_label ?? "Set")}
                      onChange={(e) =>
                        setEditingConfig((prev) => ({ ...prev, unit_label: e.target.value }))
                      }
                      className="mt-1 min-h-10 w-full rounded-lg border border-border bg-card px-2.5 text-sm"
                    />
                  </label>
                  <label className="text-xs font-semibold">
                    {t("cfgBestOf")}
                    <input
                      type="number"
                      min={1}
                      max={9}
                      value={Number(editingConfig.best_of ?? 3)}
                      onChange={(e) =>
                        setEditingConfig((prev) => ({
                          ...prev,
                          best_of: Math.max(1, Number(e.target.value) || 1),
                        }))
                      }
                      className="mt-1 min-h-10 w-full rounded-lg border border-border bg-card px-2.5 text-sm tabular-nums"
                    />
                  </label>
                  <label className="text-xs font-semibold">
                    {t("cfgPointsToWin")}
                    <input
                      type="number"
                      min={1}
                      max={200}
                      value={Number(editingConfig.points_to_win ?? 21)}
                      onChange={(e) =>
                        setEditingConfig((prev) => ({
                          ...prev,
                          points_to_win: Math.max(1, Number(e.target.value) || 1),
                        }))
                      }
                      className="mt-1 min-h-10 w-full rounded-lg border border-border bg-card px-2.5 text-sm tabular-nums"
                    />
                  </label>
                  <label className="flex items-center gap-2 self-end pb-2 text-xs font-semibold">
                    <input
                      type="checkbox"
                      checked={Boolean(editingConfig.track_queen)}
                      onChange={(e) =>
                        setEditingConfig((prev) => ({ ...prev, track_queen: e.target.checked }))
                      }
                    />
                    {t("cfgTrackQueen")}
                  </label>
                </div>
              )}

              {activeModule.template_type === "WIN_DRAW_LOSS" && (
                <div className="grid gap-3 sm:grid-cols-4">
                  <label className="text-xs font-semibold">
                    {t("cfgPointsWin")}
                    <input
                      type="number"
                      step="0.5"
                      value={Number(editingConfig.points_win ?? 1)}
                      onChange={(e) =>
                        setEditingConfig((prev) => ({
                          ...prev,
                          points_win: Number(e.target.value) || 0,
                        }))
                      }
                      className="mt-1 min-h-10 w-full rounded-lg border border-border bg-card px-2.5 text-sm tabular-nums"
                    />
                  </label>
                  <label className="text-xs font-semibold">
                    {t("cfgPointsDraw")}
                    <input
                      type="number"
                      step="0.5"
                      value={Number(editingConfig.points_draw ?? 0.5)}
                      onChange={(e) =>
                        setEditingConfig((prev) => ({
                          ...prev,
                          points_draw: Number(e.target.value) || 0,
                        }))
                      }
                      className="mt-1 min-h-10 w-full rounded-lg border border-border bg-card px-2.5 text-sm tabular-nums"
                    />
                  </label>
                  <label className="text-xs font-semibold">
                    {t("cfgTimeControl")}
                    <input
                      type="text"
                      value={String(editingConfig.default_time_control ?? "10+5")}
                      onChange={(e) =>
                        setEditingConfig((prev) => ({
                          ...prev,
                          default_time_control: e.target.value,
                        }))
                      }
                      className="mt-1 min-h-10 w-full rounded-lg border border-border bg-card px-2.5 text-sm"
                    />
                  </label>
                  <label className="flex items-center gap-2 self-end pb-2 text-xs font-semibold">
                    <input
                      type="checkbox"
                      checked={editingConfig.allow_draw !== false}
                      onChange={(e) =>
                        setEditingConfig((prev) => ({ ...prev, allow_draw: e.target.checked }))
                      }
                    />
                    {t("cfgAllowDraw")}
                  </label>
                </div>
              )}

              {activeModule.template_type === "CRICKET_INNINGS" && (
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className="text-xs font-semibold">
                    {t("cfgOversPerSide")}
                    <input
                      type="number"
                      min={1}
                      max={50}
                      value={Number(editingConfig.overs_per_side ?? 10)}
                      onChange={(e) =>
                        setEditingConfig((prev) => ({
                          ...prev,
                          overs_per_side: Math.max(1, Number(e.target.value) || 1),
                        }))
                      }
                      className="mt-1 min-h-10 w-full rounded-lg border border-border bg-card px-2.5 text-sm tabular-nums"
                    />
                  </label>
                  <label className="text-xs font-semibold">
                    {t("cfgPlayersPerTeam")}
                    <input
                      type="number"
                      min={2}
                      max={15}
                      value={Number(editingConfig.players_per_team ?? 11)}
                      onChange={(e) =>
                        setEditingConfig((prev) => ({
                          ...prev,
                          players_per_team: Math.max(2, Number(e.target.value) || 2),
                        }))
                      }
                      className="mt-1 min-h-10 w-full rounded-lg border border-border bg-card px-2.5 text-sm tabular-nums"
                    />
                  </label>
                </div>
              )}

              {activeModule.template_type === "GENERIC_SCORE" && (
                <div className="grid gap-3 sm:grid-cols-3">
                  <label className="text-xs font-semibold">
                    {t("scoreUnitPlaceholder")}
                    <input
                      type="text"
                      value={String(editingConfig.score_unit ?? "Points")}
                      onChange={(e) =>
                        setEditingConfig((prev) => ({ ...prev, score_unit: e.target.value }))
                      }
                      className="mt-1 min-h-10 w-full rounded-lg border border-border bg-card px-2.5 text-sm"
                    />
                  </label>
                  <label className="flex items-center gap-2 self-end pb-2 text-xs font-semibold">
                    <input
                      type="checkbox"
                      checked={editingConfig.higher_is_better !== false}
                      onChange={(e) =>
                        setEditingConfig((prev) => ({
                          ...prev,
                          higher_is_better: e.target.checked,
                        }))
                      }
                    />
                    {t("cfgHigherIsBetter")}
                  </label>
                  <label className="flex items-center gap-2 self-end pb-2 text-xs font-semibold">
                    <input
                      type="checkbox"
                      checked={editingConfig.allow_draw !== false}
                      onChange={(e) =>
                        setEditingConfig((prev) => ({ ...prev, allow_draw: e.target.checked }))
                      }
                    />
                    {t("cfgAllowDraw")}
                  </label>
                </div>
              )}

              {activeModule.template_type === "JUDGE_RUBRIC" && (
                <div className="space-y-3">
                  {Boolean((activeModule as unknown as { has_existing_scores?: boolean }).has_existing_scores) && (
                    <div className="rounded-lg border border-amber-300 bg-amber-50 p-2.5 text-xs font-medium text-amber-900 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-200">
                      {tCultural("existingScoresWarning")}
                    </div>
                  )}
                  <div className="space-y-2">
                    {parseRubricConfig(editingConfig).criteria.map((crit, cIdx, allCrits) => {
                      const updateCrit = (patch: Partial<JudgeRubricCriterion>) => {
                        const list = [...parseRubricConfig(editingConfig).criteria];
                        list[cIdx] = { ...list[cIdx], ...patch };
                        setEditingConfig((prev) => ({ ...prev, criteria: list }));
                      };
                      const moveCrit = (delta: -1 | 1) => {
                        const list = [...parseRubricConfig(editingConfig).criteria];
                        const target = cIdx + delta;
                        if (target < 0 || target >= list.length) return;
                        [list[cIdx], list[target]] = [list[target], list[cIdx]];
                        setEditingConfig((prev) => ({ ...prev, criteria: list }));
                      };
                      const removeCrit = () => {
                        const list = parseRubricConfig(editingConfig).criteria.filter(
                          (_, i) => i !== cIdx,
                        );
                        if (list.length > 0) {
                          setEditingConfig((prev) => ({ ...prev, criteria: list }));
                        }
                      };
                      return (
                        <div key={`${crit.key}-${cIdx}`} className="grid gap-2 sm:grid-cols-12">
                          <input
                            type="text"
                            value={crit.label}
                            onChange={(e) => updateCrit({ label: e.target.value })}
                            placeholder={tCultural("criterionLabelPlaceholder")}
                            className="min-h-10 rounded-lg border border-border bg-card px-2.5 text-sm sm:col-span-5"
                          />
                          <input
                            type="number"
                            min={1}
                            max={1000}
                            value={crit.max_score}
                            onChange={(e) =>
                              updateCrit({ max_score: Math.max(1, Number(e.target.value) || 10) })
                            }
                            placeholder={tCultural("criterionMaxPlaceholder")}
                            className="min-h-10 rounded-lg border border-border bg-card px-2.5 text-sm tabular-nums sm:col-span-2"
                          />
                          <input
                            type="number"
                            step="0.1"
                            min={0.1}
                            max={100}
                            value={crit.weight}
                            onChange={(e) =>
                              updateCrit({ weight: Math.max(0.1, Number(e.target.value) || 1) })
                            }
                            placeholder={tCultural("criterionWeightPlaceholder")}
                            className="min-h-10 rounded-lg border border-border bg-card px-2.5 text-sm tabular-nums sm:col-span-2"
                          />
                          <div className="flex items-center gap-1 sm:col-span-3">
                            <button
                              type="button"
                              disabled={cIdx === 0}
                              onClick={() => moveCrit(-1)}
                              aria-label={tCultural("moveUp")}
                              className="min-h-10 rounded-lg border border-border px-2 text-xs font-bold hover:bg-muted disabled:opacity-40"
                            >
                              ↑
                            </button>
                            <button
                              type="button"
                              disabled={cIdx === allCrits.length - 1}
                              onClick={() => moveCrit(1)}
                              aria-label={tCultural("moveDown")}
                              className="min-h-10 rounded-lg border border-border px-2 text-xs font-bold hover:bg-muted disabled:opacity-40"
                            >
                              ↓
                            </button>
                            <button
                              type="button"
                              onClick={removeCrit}
                              className="min-h-10 flex-1 rounded-lg border border-rose-300 px-2 text-xs font-semibold text-rose-700 hover:bg-rose-50 dark:border-rose-900 dark:text-rose-300"
                            >
                              {tCultural("removeCriterionBtn")}
                            </button>
                          </div>
                        </div>
                      );
                    })}
                    <button
                      type="button"
                      onClick={() => {
                        const list = [...parseRubricConfig(editingConfig).criteria];
                        const nextIdx = list.length + 1;
                        list.push({
                          key: `criterion_${nextIdx}_${Date.now().toString(36).slice(-3)}`,
                          label: `Criterion ${nextIdx}`,
                          max_score: 10,
                          weight: 1.0,
                        });
                        setEditingConfig((prev) => ({ ...prev, criteria: list }));
                      }}
                      className="rounded-lg border border-indigo-300 bg-indigo-50 px-3 py-1.5 text-xs font-bold text-indigo-800 hover:bg-indigo-100 dark:border-indigo-800 dark:bg-indigo-950 dark:text-indigo-200"
                    >
                      {tCultural("addCriterionBtn")}
                    </button>
                  </div>
                  <label className="flex items-center gap-2 text-xs font-semibold">
                    <input
                      type="checkbox"
                      checked={Boolean(editingConfig.show_individual_judge_scores_publicly)}
                      onChange={(e) =>
                        setEditingConfig((prev) => ({
                          ...prev,
                          show_individual_judge_scores_publicly: e.target.checked,
                        }))
                      }
                    />
                    {tCultural("showIndividualScoresToggle")}
                  </label>
                </div>
              )}

              {activeModule.template_type !== "PARTICIPATION" && (
                <button
                  type="submit"
                  disabled={savingConfig}
                  className="min-h-10 rounded-lg bg-foreground px-4 text-xs font-bold text-background"
                >
                  {activeModule.template_type === "JUDGE_RUBRIC"
                    ? tCultural("saveRubricBtn")
                    : t("saveModuleRulesBtn")}
                </button>
              )}
            </form>
          )}
        </div>
      )}

      {/* 3. Categories, Registrations & Fixtures */}
      {selectedModuleId && (
        <div className="space-y-5 rounded-xl border border-border bg-card p-5">
          <h2 className="font-heading text-lg font-bold">{t("categoriesSectionTitle")}</h2>

          <form onSubmit={handleCreateCategory} className="grid gap-2 sm:grid-cols-3">
            <BilingualField
              id="new-category-name"
              className="sm:col-span-3"
              label={t("categoryNameLabel")}
              maxLength={120}
              en={newCatName}
              hi={newCatNameHi}
              onEn={setNewCatName}
              onHi={setNewCatNameHi}
            />
            <select
              value={newCatEntry}
              onChange={(e) => setNewCatEntry(e.target.value)}
              className="min-h-11 rounded-lg border border-border bg-background px-3 text-sm"
            >
              <option value="SOLO">Solo</option>
              <option value="DOUBLES">Doubles</option>
              <option value="TEAM">Team</option>
              <option value="GROUP">Group</option>
            </select>
            <select
              value={newCatFormat}
              onChange={(e) => setNewCatFormat(e.target.value)}
              className="min-h-11 rounded-lg border border-border bg-background px-3 text-sm"
            >
              <option value="KNOCKOUT">Knockout</option>
              <option value="ROUND_ROBIN">Round-Robin</option>
              <option value="MANUAL">Manual</option>
            </select>
            <button
              type="submit"
              className="min-h-11 rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground"
            >
              {t("addCategoryBtn")}
            </button>
          </form>

          {categories.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {categories.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => setSelectedCategoryId(c.id)}
                  className={`min-h-10 rounded-full px-4 text-xs font-bold ${
                    c.id === selectedCategoryId
                      ? "bg-foreground text-background"
                      : "border border-border bg-background text-muted-foreground"
                  }`}
                >
                  {pickField(locale, c, "name")} ({c.format})
                </button>
              ))}
            </div>
          )}

          {activeCategory && (
            <form
              onSubmit={handleSaveCategoryNames}
              className="flex flex-wrap items-end gap-2 rounded-lg border border-border bg-background p-4"
            >
              <BilingualField
                id="category-name"
                className="min-w-0 flex-1"
                label={t("groupNameLabel")}
                maxLength={120}
                en={catName}
                hi={catNameHi}
                onEn={setCatName}
                onHi={setCatNameHi}
              />
              <button
                type="submit"
                className="min-h-11 rounded-lg border border-border bg-muted px-4 text-sm font-semibold hover:border-primary"
              >
                {t("saveNamesBtn")}
              </button>
            </form>
          )}

          {activeCategory && activeFestival && (
            <GroupRulePicker
              categoryId={activeCategory.id}
              divisionId={activeCategory.division?.id ?? null}
              onSaved={async (message, err) => {
                await loadFestivalTree(activeFestival.slug);
                notify(message, err ?? null);
              }}
            />
          )}

          {activeCategory && (
            <div className="grid gap-6 border-t border-border pt-5 lg:grid-cols-2">
              {/* Registrations & Check-In */}
              <div className="space-y-3">
                <h3 className="flex items-center gap-2 font-heading text-base font-bold">
                  <UserCheck className="h-4 w-4 text-primary" />
                  {t("registrationsTitle")} ({registrations.length})
                </h3>

                <form onSubmit={handleAddRegistration} className="grid gap-2 sm:grid-cols-3">
                  <select
                    value={regMemberId}
                    onChange={(e) => setRegMemberId(e.target.value)}
                    className="min-h-11 rounded-lg border border-border bg-background px-2.5 text-sm"
                  >
                    <option value="">{t("selectMemberOrGuest")}</option>
                    {membersPool.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.full_name}
                        {m.is_guest_profile ? " (Guest)" : ""}
                      </option>
                    ))}
                  </select>

                  {regMember && regMisfit.length > 0 && (
                    <p className="text-sm text-amber-800 sm:col-span-3 dark:text-amber-300">
                      {tJoin("staffWarn", {
                        name: regMember.full_name,
                        why: regMisfit.map((p) => tJoin(`why.${p}`)).join(" "),
                      })}
                    </p>
                  )}

                  {activeCategory.entry_type !== "SOLO" && (
                    <input
                      type="text"
                      placeholder={t("teamNamePlaceholder")}
                      value={regTeamName}
                      onChange={(e) => setRegTeamName(e.target.value)}
                      className="min-h-11 rounded-lg border border-border bg-background px-2.5 text-sm"
                    />
                  )}

                  <div className="flex gap-2">
                    <input
                      type="number"
                      min={1}
                      placeholder={t("seedOptional")}
                      value={regSeed}
                      onChange={(e) => setRegSeed(e.target.value)}
                      className="min-h-11 w-20 rounded-lg border border-border bg-background px-2.5 text-sm tabular-nums"
                    />
                    <button
                      type="submit"
                      className="min-h-11 flex-1 rounded-lg bg-primary px-3 text-xs font-bold text-primary-foreground"
                    >
                      {t("addEntryBtn")}
                    </button>
                  </div>
                </form>

                {activeCategory.entry_type === "SOLO" && (
                  <>
                    <button
                      type="button"
                      onClick={() => setEnterManyOpen(true)}
                      className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-lg border border-primary/40 bg-primary/5 px-3 text-sm font-semibold text-primary hover:bg-primary/10"
                    >
                      <Users className="h-4 w-4" />
                      {t("enterManyBtn")}
                    </button>
                    <EnterManySheet
                      open={enterManyOpen}
                      onOpenChange={setEnterManyOpen}
                      categoryId={activeCategory.id}
                      groupName={pickField(locale, activeCategory, "name")}
                      group={activeCategory}
                      people={membersPool}
                      enteredIds={enteredIds}
                      onDone={() => loadCategory(activeCategory.id)}
                    />
                  </>
                )}

                {(activeCategory.entry_type === "TEAM" || activeCategory.entry_type === "DOUBLES") && (
                  <Link
                    href={`/work/teams/enter/${activeCategory.id}`}
                    className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-lg border border-primary/40 bg-primary/5 px-3 text-sm font-semibold text-primary hover:bg-primary/10"
                  >
                    <Users className="h-4 w-4" />
                    {tTeams("enterTeamsHint")}
                  </Link>
                )}

                <div className="max-h-72 space-y-2 overflow-y-auto">
                  {registrations.map((reg) => (
                    <div
                      key={reg.id}
                      className="flex items-center justify-between rounded-lg border border-border bg-background px-3 py-2 text-sm"
                    >
                      <div>
                        <span className="font-semibold">
                          {reg.seed_number ? `#${reg.seed_number} ` : ""}
                          {reg.display_name}
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => void handleToggleCheckIn(reg)}
                        className={`inline-flex min-h-9 items-center gap-1 rounded-full px-3 text-xs font-semibold ${
                          reg.status === "CHECKED_IN"
                            ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                            : "bg-muted text-muted-foreground"
                        }`}
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        {reg.status}
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              {/* Fixtures & Matches (Games) OR Cultural Lineup & Judge Results */}
              {activeModule &&
              (activeModule.kind === "CULTURAL" ||
                activeModule.kind === "OTHER" ||
                activeModule.template_type === "JUDGE_RUBRIC" ||
                activeModule.template_type === "PARTICIPATION") ? (
                <div className="space-y-4">
                  {activeModule.template_type === "JUDGE_RUBRIC" && (
                    <div className="flex justify-end">
                      <Link
                        href={`/work/judge/${activeCategory.id}`}
                        className="inline-flex min-h-10 items-center rounded-lg bg-indigo-600 px-4 text-xs font-bold text-white hover:bg-indigo-700"
                      >
                        {tCultural("openJudgeSheet")}
                      </Link>
                    </div>
                  )}
                  <CulturalLineupManager
                    categoryId={activeCategory.id}
                    templateType={activeModule.template_type}
                    performances={performances}
                    onChanged={() => loadCategory(activeCategory.id)}
                  />
                  {activeModule.template_type === "JUDGE_RUBRIC" && (
                    <CulturalResultsPanel
                      categoryId={activeCategory.id}
                      onPublishedChange={() => loadCategory(activeCategory.id)}
                    />
                  )}
                </div>
              ) : (
              <div className="space-y-4">
                <h3 className="flex items-center gap-2 font-heading text-base font-bold">
                  <GitBranch className="h-4 w-4 text-primary" />
                  {t("fixturesTitle")} ({matches.length})
                </h3>

                {/* Spec 012: make the draw, or the quick bracket */}
                <div className="space-y-2 rounded-lg border border-border bg-background p-3">
                  <Link
                    href={`/work/draw/${activeCategory.id}`}
                    className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-lg bg-primary px-4 text-sm font-bold text-primary-foreground"
                  >
                    <GitBranch className="h-4 w-4" />
                    {t("makeDrawBtn")}
                  </Link>
                  <button
                    type="button"
                    onClick={() => void handleQuickDraw(false)}
                    className="inline-flex min-h-12 w-full items-center justify-center rounded-lg border border-border px-4 text-sm font-semibold hover:border-primary"
                  >
                    {t("quickDrawBtn")}
                  </button>
                  {confirmReplaceNeeded && (
                    <div className="space-y-2 rounded-lg bg-amber-50 p-3 text-sm dark:bg-amber-950/40">
                      <p className="font-semibold">{t("confirmQuick")}</p>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() => void handleQuickDraw(true)}
                          className="min-h-11 flex-1 rounded-lg bg-amber-600 px-3 font-bold text-white"
                        >
                          {t("confirmReplaceBtn")}
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmReplaceNeeded(false)}
                          className="min-h-11 flex-1 rounded-lg border border-border px-3 font-semibold"
                        >
                          {t("deleteGameNo")}
                        </button>
                      </div>
                    </div>
                  )}
                </div>

                {/* Add Manual Match */}
                <form
                  onSubmit={handleCreateManualMatch}
                  className="space-y-2 rounded-lg border border-border bg-background p-3"
                >
                  <div className="flex items-center gap-1.5 text-xs font-bold text-muted-foreground uppercase">
                    <Swords className="h-3.5 w-3.5" />
                    {t("addManualMatchTitle")}
                  </div>
                  <div className="grid gap-2 sm:grid-cols-2">
                    <select
                      value={manualSideA}
                      onChange={(e) => setManualSideA(e.target.value)}
                      className="min-h-10 rounded-lg border border-border bg-card px-2.5 text-xs"
                    >
                      <option value="">Side A</option>
                      {registrations.map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.display_name}
                        </option>
                      ))}
                    </select>
                    <select
                      value={manualSideB}
                      onChange={(e) => setManualSideB(e.target.value)}
                      className="min-h-10 rounded-lg border border-border bg-card px-2.5 text-xs"
                    >
                      <option value="">Side B</option>
                      {registrations.map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.display_name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="grid gap-2 sm:grid-cols-3">
                    <input
                      type="text"
                      value={manualRound}
                      onChange={(e) => setManualRound(e.target.value)}
                      placeholder="Round 1"
                      className="min-h-10 rounded-lg border border-border bg-card px-2.5 text-xs"
                    />
                    <input
                      type="text"
                      value={manualCourt}
                      onChange={(e) => setManualCourt(e.target.value)}
                      placeholder="Court / Board"
                      className="min-h-10 rounded-lg border border-border bg-card px-2.5 text-xs"
                    />
                    <button
                      type="submit"
                      className="min-h-10 rounded-lg bg-foreground px-3 text-xs font-bold text-background"
                    >
                      {t("addMatchBtn")}
                    </button>
                  </div>
                </form>

                {/* Matches list with quick Score links */}
                <div className="max-h-60 space-y-2 overflow-y-auto">
                  {matches.map((m) => (
                    <div
                      key={m.id}
                      className="flex items-center justify-between gap-2 rounded-lg border border-border bg-background px-3 py-2 text-xs"
                    >
                      <div className="min-w-0">
                        <div className="font-bold">
                          {m.round_label}: {m.side_a_name} vs {m.side_b_name}
                        </div>
                        <div className="text-muted-foreground tabular-nums">
                          {String(m.score_payload?.summary ?? m.status)}
                        </div>
                      </div>
                      {confirmDeleteMatch === m.id ? (
                        <div className="flex shrink-0 gap-1.5">
                          <button
                            type="button"
                            onClick={() => void handleDeleteMatch(m.id)}
                            className="min-h-11 rounded-md bg-destructive px-3 font-bold text-destructive-foreground"
                          >
                            {t("deleteMatchYes")}
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteMatch("")}
                            className="min-h-11 rounded-md border border-border px-3 font-bold"
                          >
                            {t("deleteGameNo")}
                          </button>
                        </div>
                      ) : (
                        <div className="flex shrink-0 gap-1.5">
                          {canDeleteMatch(m) && (
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteMatch(m.id)}
                              aria-label={t("deleteMatch")}
                              className="min-h-11 rounded-md border border-destructive/40 px-3 font-bold text-destructive hover:bg-destructive/10"
                            >
                              {t("deleteMatch")}
                            </button>
                          )}
                          {!m.score_payload?.bye && (
                            <Link
                              href={`/work/score/${m.id}`}
                              className="inline-flex min-h-11 items-center rounded-md bg-primary/10 px-3 font-bold text-primary hover:bg-primary/20"
                            >
                              {t("scoreLink")}
                            </Link>
                          )}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
