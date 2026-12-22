"use client";

import { apiFetch, type DirectoryMember, type GroupStandings, type PodiumPlace, type PublicCoordinatorOption } from "@moc-community/api-client";
import { ArrowLeft, Award, MessageCircle, Phone, Plus, Printer, Trash2, Users } from "lucide-react";
import { useParams, useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { BracketTabsMobile } from "@/components/domain/BracketTabsMobile";
import { BracketTreeDesktop } from "@/components/domain/BracketTreeDesktop";
import { CulturalLineupView } from "@/components/domain/CulturalLineupView";
import { EventFeedbackSection } from "@/components/domain/events/event-feedback-section";
import { IntakeExtrasFields } from "@/components/domain/events/intake-extras-fields";
import { JoinPanel } from "@/components/domain/events/join-panel";
import { RegistrationClosed } from "@/components/domain/events/registration-closed";
import { ParticipantSheet } from "@/components/domain/events/participant-sheet";
import { QuickResultSheet } from "@/components/domain/events/quick-result-sheet";
import { ShareButton } from "@/components/domain/ShareButton";
import { StandingsTable } from "@/components/domain/StandingsTable";
import { GroupTables, goingThrough } from "@/components/domain/bracket/group-tables";
import { InfoTip } from "@/components/ui/info-tip";
import { Link } from "@/i18n/routing";
import {
  orderActivityTabs,
  resolveDefaultActivityTab,
  type ActivityTabKey,
} from "@/lib/events/activity-tabs";
import { orOffline } from "@/lib/connection";
import {
  createCategoryRegistration,
  fetchCategoryDetail,
  fetchDraw,
  fetchFestivalDetail,
  fetchModuleDetail,
} from "@/lib/events/api";
import {
  asIntakePrompts,
  closingTime,
  hasPassed,
  intakeExtrasProblem,
  type IntakeAnswers,
} from "@/lib/events/intake";
import type { ParticipantSheetCounts } from "@/lib/events/sheet-api";
import { computeLocalStandings, localLineupSizes, type StandingsRowView } from "@/lib/events/standings";
import {
  localDb,
  type LocalCategoryRecord,
  type LocalMatchRecord,
  type LocalModuleRecord,
  type LocalPerformanceRecord,
  type LocalRegistrationRecord,
} from "@/lib/offline/db";
import { putListedMatches } from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";

type ModuleTabKey = ActivityTabKey | "lineup";

function isStageTemplate(templateType: string | undefined): boolean {
  return templateType === "JUDGE_RUBRIC" || templateType === "PARTICIPATION";
}

function isCulturalModuleRecord(mod: LocalModuleRecord | null): boolean {
  if (!mod) return false;
  return (
    mod.kind === "CULTURAL" ||
    mod.kind === "OTHER" ||
    mod.template_type === "JUDGE_RUBRIC" ||
    mod.template_type === "PARTICIPATION"
  );
}

function resolveModuleDefaultTab(opts: {
  isCultural: boolean;
  format?: string;
  requestedTab?: string | null;
  drawLocked: boolean;
  matchesCount: number;
  performancesCount: number;
}): ModuleTabKey {
  if (opts.isCultural) {
    const req = (opts.requestedTab ?? "").trim().toLowerCase();
    if (req === "participants") return "participants";
    if (req === "lineup" || req === "winners") return "lineup";
    if (!opts.drawLocked && opts.performancesCount === 0) return "participants";
    return "lineup";
  }
  return resolveDefaultActivityTab(opts);
}

function ModuleDetailInner() {
  const params = useParams<{ slug: string; moduleSlug: string }>();
  const searchParams = useSearchParams();
  const slug = String(params?.slug ?? "");
  const moduleSlug = String(params?.moduleSlug ?? "");
  const requestedTab = searchParams.get("tab");
  const t = useTranslations("events");
  const tBracket = useTranslations("bracketPage");
  const tsc = useTranslations("scorecardPublic");
  const locale = useLocale();
  const tCultural = useTranslations("cultural");
  const tTeams = useTranslations("teams");
  const tJoin = useTranslations("join");
  const tIntake = useTranslations("intake");
  const tCoord = useTranslations("coordinators");
  const tDirectPodium = useTranslations("directPodium");
  const { session } = useAuth();

  const [whoCanJoin, setWhoCanJoin] = useState<string>("STAFF");
  const [publicIntakeOpen, setPublicIntakeOpen] = useState(false);
  const [festivalInfo, setFestivalInfo] = useState<{
    fee_instructions?: string;
    fee_instructions_hi?: string;
    entries_close_at?: string | null;
  }>({});
  const [coordinators, setCoordinators] = useState<PublicCoordinatorOption[]>([]);
  const tRally = useTranslations("rally");
  const [quickMatch, setQuickMatch] = useState<LocalMatchRecord | null>(null);
  const [moduleData, setModuleData] = useState<LocalModuleRecord | null>(null);
  const [categories, setCategories] = useState<LocalCategoryRecord[]>([]);
  const [selectedCatId, setSelectedCatId] = useState<string>("");
  const [registrations, setRegistrations] = useState<LocalRegistrationRecord[]>([]);
  const [matches, setMatches] = useState<LocalMatchRecord[]>([]);
  const [performances, setPerformances] = useState<LocalPerformanceRecord[]>([]);
  const [standings, setStandings] = useState<StandingsRowView[]>([]);
  const [groupStandings, setGroupStandings] = useState<GroupStandings[]>([]);
  const [podiumPlaces, setPodiumPlaces] = useState<PodiumPlace[]>([]);
  const [nowOnStageSlot, setNowOnStageSlot] = useState<number | null>(null);
  const [upNextSlot, setUpNextSlot] = useState<number | null>(null);
  const [drawLocked, setDrawLocked] = useState(false);
  const [sheetCounts, setSheetCounts] = useState<ParticipantSheetCounts | null>(null);
  const [activeTab, setActiveTab] = useState<ModuleTabKey>("participants");
  const userPickedTabRef = useRef(false);
  const userPickedCatRef = useRef(false);
  const loadCatSeqRef = useRef(0);
  const requestedTabRef = useRef<string | null>(requestedTab);
  requestedTabRef.current = requestedTab;

  // Self-registration state
  const [showRegForm, setShowRegForm] = useState(false);
  const [joinKey, setJoinKey] = useState(0);
  const [teamName, setTeamName] = useState("");
  const [performanceTitle, setPerformanceTitle] = useState("");
  const [teammates, setTeammates] = useState<
    Array<{ member_id: string; guest_name: string; role_label: string }>
  >([]);
  const [intakeAnswers, setIntakeAnswers] = useState<IntakeAnswers>({});
  const [rulesAccepted, setRulesAccepted] = useState(false);
  const [directoryMembers, setDirectoryMembers] = useState<DirectoryMember[]>([]);
  const [regMessage, setRegMessage] = useState<string | null>(null);
  const [regError, setRegError] = useState<string | null>(null);
  const [submittingReg, setSubmittingReg] = useState(false);

  const canScore = Boolean(session?.has_workspace_access);

  const loadCategoryData = useCallback(
    async (
      cat: LocalCategoryRecord,
      mod: LocalModuleRecord,
      opts?: { applyDefaultTab?: boolean; requestedTab?: string | null },
    ) => {
      const seq = ++loadCatSeqRef.current;
      const moduleIsLocked = mod.live_status === "LIVE" || mod.live_status === "COMPLETED";
      const cachedRegs = await localDb.registrations.where("category_id").equals(cat.id).toArray();
      const cachedMatches = await localDb.matches.where("category_id").equals(cat.id).toArray();
      const cachedPerfs = await localDb.performances
        .where("category_id")
        .equals(cat.id)
        .sortBy("order_number");
      const cachedPodium = await localDb.category_podiums.get(cat.id).catch(() => undefined);
      if (seq !== loadCatSeqRef.current) return;
      if (cachedPodium?.winners_published && Array.isArray(cachedPodium.podium_places)) {
        setPodiumPlaces(
          cachedPodium.podium_places.map((p) => ({
            rank: p.rank,
            registration_id: p.registration_id,
            name: p.name ?? "",
            avatar_url: p.avatar_url ?? null,
            result_note: p.result_note ?? "",
          })),
        );
      } else {
        setPodiumPlaces([]);
      }
      const isCultural = isCulturalModuleRecord(mod);
      if (cachedRegs.length > 0 || cachedMatches.length > 0 || cachedPerfs.length > 0) {
        setRegistrations(cachedRegs);
        setMatches(cachedMatches);
        setPerformances(cachedPerfs);
        if (cat.format === "ROUND_ROBIN") {
          setStandings(
            computeLocalStandings(
              cachedRegs,
              cachedMatches,
              mod.template_type,
              mod.template_config,
              await localLineupSizes(cachedMatches.map((m) => m.id)),
            ),
          );
        }
        if (opts?.applyDefaultTab && !userPickedTabRef.current) {
          setActiveTab(
            resolveModuleDefaultTab({
              isCultural,
              format: cat.format,
              requestedTab: opts.requestedTab,
              drawLocked: moduleIsLocked,
              matchesCount: cachedMatches.length,
              performancesCount: cachedPerfs.length,
            }),
          );
        }
      }

      const stageOnly = isStageTemplate(mod.template_type);
      const [res, drawRes] = await Promise.all([
        fetchCategoryDetail(cat.id),
        stageOnly ? Promise.resolve(null) : fetchDraw(cat.id).catch(() => null),
      ]);
      if (seq !== loadCatSeqRef.current) return;
      const isLocked = Boolean(
        moduleIsLocked || (drawRes?.ok && drawRes.data?.draw?.state === "LOCKED"),
      );
      setDrawLocked(isLocked);

      if (res.ok && res.data) {
        const regs = (res.data.registrations ?? []) as unknown as LocalRegistrationRecord[];
        const ms = (res.data.matches ?? []) as unknown as LocalMatchRecord[];
        const perfs = (res.data.performances ?? []) as unknown as LocalPerformanceRecord[];
        setRegistrations(regs);
        setMatches(ms);
        setPerformances(perfs);
        setGroupStandings(res.data.group_standings ?? []);
        setNowOnStageSlot(res.data.now_on_stage_slot ?? null);
        setUpNextSlot(res.data.up_next_slot ?? null);
        setPodiumPlaces(
          res.data.winners_published && Array.isArray(res.data.podium)
            ? res.data.podium
            : [],
        );
        if (cat.format === "ROUND_ROBIN") {
          setStandings(
            (res.data.standings as unknown as StandingsRowView[]) ??
              computeLocalStandings(regs, ms, mod.template_type, mod.template_config),
          );
        } else {
          setStandings([]);
        }
        if (opts?.applyDefaultTab && !userPickedTabRef.current) {
          setActiveTab(
            resolveModuleDefaultTab({
              isCultural,
              format: cat.format,
              requestedTab: opts.requestedTab,
              drawLocked: isLocked,
              matchesCount: ms.length,
              performancesCount: perfs.length,
            }),
          );
        }
        if (regs.length) await localDb.registrations.bulkPut(regs).catch(() => {});
        if (ms.length) await putListedMatches(ms).catch(() => {});
        if (perfs.length) await localDb.performances.bulkPut(perfs).catch(() => {});
      } else if (opts?.applyDefaultTab && !userPickedTabRef.current) {
        setActiveTab(
          resolveModuleDefaultTab({
            isCultural,
            format: cat.format,
            requestedTab: opts.requestedTab,
            drawLocked: isLocked,
            matchesCount: cachedMatches.length,
            performancesCount: cachedPerfs.length,
          }),
        );
      }
    },
    [],
  );

  useEffect(() => {
    let active = true;
    userPickedCatRef.current = false;
    userPickedTabRef.current = false;
    async function load() {
      const fest = await localDb.festivals.where("slug").equals(slug).first();
      let localMod: LocalModuleRecord | undefined;
      if (fest) {
        if (active) {
          setPublicIntakeOpen(Boolean(fest.public_intake_open));
          setFestivalInfo(fest);
        }
        const modList = await localDb.modules.where("festival_id").equals(fest.id).toArray();
        localMod = modList.find((m) => m.slug === moduleSlug);
        if (active && localMod) {
          setModuleData(localMod);
          const localCats = await localDb.categories
            .where("module_id")
            .equals(localMod.id)
            .toArray();
          setCategories(localCats);
          if (localCats[0]) {
            setSelectedCatId(localCats[0].id);
            await loadCategoryData(localCats[0], localMod, {
              applyDefaultTab: true,
              requestedTab: requestedTabRef.current,
            });
          }
        }
      }

      const [festRes, res] = await Promise.all([
        fetchFestivalDetail(slug).catch(() => null),
        fetchModuleDetail(slug, moduleSlug),
      ]);
      if (active && festRes && festRes.ok && festRes.data) {
        setWhoCanJoin(festRes.data.who_can_join ?? "STAFF");
        setPublicIntakeOpen(Boolean(festRes.data.public_intake_open));
        setFestivalInfo(festRes.data);
      }
      if (active && res.ok && res.data) {
        const modRec = res.data as unknown as LocalModuleRecord;
        const catRecs = (res.data.categories ?? []) as unknown as LocalCategoryRecord[];
        setModuleData(modRec);
        setCategories(catRecs);
        setCoordinators(res.data.coordinators ?? []);
        await localDb.modules.put(modRec).catch(() => {});
        if (catRecs.length) await localDb.categories.bulkPut(catRecs).catch(() => {});
        if (catRecs[0] && !userPickedCatRef.current) {
          setSelectedCatId((prev) => prev || catRecs[0].id);
          await loadCategoryData(catRecs[0], modRec, {
            applyDefaultTab: true,
            requestedTab: requestedTabRef.current,
          });
        }
      }
    }
    if (slug && moduleSlug) void load();
    return () => {
      active = false;
    };
  }, [slug, moduleSlug, loadCategoryData]);

  useEffect(() => {
    if (showRegForm && session?.authenticated) {
      void apiFetch<DirectoryMember[]>("/api/v1/directory/").then((r) => {
        if (r.ok && r.data) setDirectoryMembers(r.data);
      });
    }
  }, [showRegForm, session?.authenticated]);

  const activeCategory = categories.find((c) => c.id === selectedCatId) ?? null;
  const treeMatches = matches.filter((m) => m.stage !== "GROUP");
  const matchById = new Map(matches.map((m) => [m.id, m]));
  const canClearMatch = (m: LocalMatchRecord): boolean => {
    if (!m.next_match_id) return true;
    const next = matchById.get(m.next_match_id);
    if (!next) return true;
    return next.status === "SCHEDULED";
  };

  const handleSelectCategory = (cat: LocalCategoryRecord) => {
    userPickedCatRef.current = true;
    userPickedTabRef.current = false;
    setSelectedCatId(cat.id);
    setSheetCounts(null);
    setDrawLocked(
      Boolean(moduleData && (moduleData.live_status === "LIVE" || moduleData.live_status === "COMPLETED")),
    );
    setRegMessage(null);
    setRegError(null);
    setShowRegForm(false);
    setActiveTab("participants");
    if (moduleData) {
      void loadCategoryData(cat, moduleData, { applyDefaultTab: true, requestedTab: null });
    }
  };

  const intakePrompts = asIntakePrompts(moduleData?.intake_prompts);
  const rulesRequired = Boolean(moduleData?.rules_declaration_required);

  const handleSelfRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeCategory || !moduleData) return;
    setRegError(null);
    setRegMessage(null);
    const problem = intakeExtrasProblem(intakePrompts, intakeAnswers, {
      required: rulesRequired,
      accepted: rulesAccepted,
    });
    if (problem) {
      setRegError(tIntake(problem));
      return;
    }
    setSubmittingReg(true);

    const extras = {
      ...(intakePrompts.length > 0 ? { custom_responses: intakeAnswers } : {}),
      ...(rulesRequired ? { rules_declaration_accepted: rulesAccepted } : {}),
    };
    const payload =
      activeCategory.entry_type === "SOLO"
        ? {
            ...extras,
            ...(performanceTitle.trim() ? { performance_title: performanceTitle.trim() } : {}),
          }
        : {
            ...extras,
            team_name: teamName.trim(),
            ...(performanceTitle.trim() ? { performance_title: performanceTitle.trim() } : {}),
            teammates: teammates
              .filter((tm) => tm.member_id || tm.guest_name.trim())
              .map((tm) => ({
                member_id: tm.member_id || null,
                guest_name: tm.guest_name.trim(),
                role_label: tm.role_label.trim(),
              })),
          };

    const res = await orOffline(createCategoryRegistration(activeCategory.id, payload));
    setSubmittingReg(false);
    if (!res.ok) {
      const code = String(res.errorBody?.code ?? res.error ?? "");
      setRegError(
        tJoin.has(`error.${code}`) ? tJoin(`error.${code}`) : res.error || t("registrationFailed"),
      );
      return;
    }
    setRegMessage(t("registrationSuccess"));
    setJoinKey((k) => k + 1);
    setShowRegForm(false);
    setTeamName("");
    setPerformanceTitle("");
    setTeammates([]);
    await loadCategoryData(activeCategory, moduleData);
  };

  if (!moduleData) {
    return <div className="h-56 animate-pulse rounded-xl border border-border bg-card" />;
  }

  const isCulturalModule = isCulturalModuleRecord(moduleData);
  const entryFee = moduleData.entry_fee_amount;
  const closesAt = closingTime(moduleData, festivalInfo);
  const entriesClosed = hasPassed(closesAt);
  const feeInstructions = pickField(locale, festivalInfo, "fee_instructions");

  const tabOrder: ModuleTabKey[] = isCulturalModule
    ? ["participants", "lineup"]
    : orderActivityTabs(activeCategory?.format);
  const participantCount = sheetCounts?.total_rows ?? registrations.length;
  const isCategoryLocked =
    sheetCounts && sheetCounts.total_rows > 0
      ? sheetCounts.locked_rows > 0 && sheetCounts.unlocked_rows === 0
      : drawLocked;

  return (
    <div className="space-y-6">
      <Link
        href={`/events/${slug}`}
        className="inline-flex items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("backToFestival")}
      </Link>

      <div
        className={`rounded-xl border bg-card p-6 shadow-xs ${
          isCulturalModule ? "border-indigo-200 dark:border-indigo-900/60" : "border-border"
        }`}
      >
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <span
              className={`inline-flex rounded-full px-3 py-0.5 text-sm font-bold ${
                isCulturalModule
                  ? "bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300"
                  : "bg-orange-50 text-orange-700 dark:bg-orange-950/60 dark:text-orange-300"
              }`}
            >
              {moduleData.kind === "FUN"
                ? t("funGame")
                : moduleData.template_type === "JUDGE_RUBRIC"
                ? tCultural("rubricBadge")
                : moduleData.template_type === "PARTICIPATION"
                  ? tCultural("participationBadge")
                  : t(`templateLabels.${moduleData.template_type}`, {
                      defaultValue: moduleData.template_type,
                    })}
            </span>
            <h1 className="mt-2 font-heading text-3xl font-extrabold text-foreground">
              {pickField(locale, moduleData, "name")}
            </h1>
            {pickField(locale, moduleData, "rules_summary") && (
              <p className="mt-1.5 text-sm text-muted-foreground">
                {pickField(locale, moduleData, "rules_summary")}
              </p>
            )}
            {entryFee !== undefined && (
              <p className="mt-2 text-base font-bold text-foreground tabular-nums">
                {entryFee > 0 ? t("entryFeeLine", { amount: entryFee }) : t("freeEntry")}
              </p>
            )}
            {entryFee !== undefined && entryFee > 0 && feeInstructions && (
              <p className="mt-1 whitespace-pre-line break-words text-base text-muted-foreground">
                {feeInstructions}
              </p>
            )}
            <RegistrationClosed closesAt={closesAt} />
          </div>
          <ShareButton
            title={pickField(locale, moduleData, "name")}
            text={pickField(locale, moduleData, "rules_summary") || undefined}
          />
        </div>

        {coordinators.length > 0 && (
          <div className="mt-4 space-y-2 border-t border-border pt-4">
            <h2 className="text-base font-bold text-foreground">{tCoord("heading")}</h2>
            <div className="grid gap-2.5 sm:grid-cols-2">
              {coordinators.map((c, idx) => {
                const digits = c.show_phone && c.phone ? c.phone.replace(/\D/g, "") : "";
                const village = pickField(locale, c, "village_unit");
                return (
                  <div
                    key={`${c.name}-${idx}`}
                    className="space-y-2 rounded-xl border border-border bg-background p-3"
                  >
                    <div>
                      <p className="text-base font-semibold text-foreground">
                        {pickField(locale, c, "name")}
                        {pickField(locale, c, "role") ? (
                          <span className="font-normal text-muted-foreground">
                            {" "}
                            · {pickField(locale, c, "role")}
                          </span>
                        ) : null}
                      </p>
                      {village ? (
                        <p className="text-base text-muted-foreground">{village}</p>
                      ) : null}
                    </div>
                    {c.show_phone && c.phone ? (
                      <div className="flex flex-wrap gap-2">
                        <a
                          href={`tel:${c.phone}`}
                          className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold hover:border-primary"
                        >
                          <Phone className="h-4 w-4 shrink-0" aria-hidden="true" />
                          {tCoord("callButton")}
                        </a>
                        {digits.length >= 10 ? (
                          <a
                            href={`https://wa.me/${digits.length === 10 ? `91${digits}` : digits}`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold hover:border-primary"
                          >
                            <MessageCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
                            {tCoord("whatsappButton")}
                          </a>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>

      {/* Category Selector Pills */}
      {categories.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {categories.map((cat) => (
            <button
              key={cat.id}
              type="button"
              onClick={() => handleSelectCategory(cat)}
              className={`min-h-12 rounded-full px-4 py-2 text-base font-semibold transition-colors ${
                cat.id === selectedCatId
                  ? "bg-primary text-primary-foreground"
                  : "border border-border bg-card text-foreground hover:border-orange-300"
              }`}
            >
              {pickField(locale, cat, "name")}
            </button>
          ))}
        </div>
      )}

      {activeCategory && (
        <div className="space-y-5">
          {/* Category Info & Self-Register CTA */}
          {podiumPlaces.length > 0 &&
            (activeCategory.format === "DIRECT_PODIUM" || activeCategory.winners_published) && (
              <section className="space-y-3 rounded-2xl border border-amber-300 bg-amber-50/70 p-4 dark:border-amber-800 dark:bg-amber-950/30 sm:p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="flex items-center gap-2 font-heading text-lg font-bold text-foreground">
                      <Award className="h-5 w-5 shrink-0 text-amber-600" aria-hidden="true" />
                      <span>{tDirectPodium("publicTitle")}</span>
                    </h2>
                    <p className="text-base text-muted-foreground">
                      {tDirectPodium("publicSubtitle")}
                    </p>
                  </div>
                  <span className="inline-flex items-center rounded-full bg-emerald-600 px-3 py-1 text-base font-bold text-white">
                    {tDirectPodium("publicPublishedBadge")}
                  </span>
                </div>
                <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                  {[1, 2, 3].map((rankNum) => {
                    const winnersForRank = podiumPlaces.filter((p) => p.rank === rankNum);
                    if (winnersForRank.length === 0) return null;
                    const rankLabel =
                      rankNum === 1
                        ? tDirectPodium("rankFirst")
                        : rankNum === 2
                          ? tDirectPodium("rankSecond")
                          : tDirectPodium("rankThird");
                    const isTied = winnersForRank.length > 1;
                    return (
                      <div
                        key={rankNum}
                        className="space-y-2 rounded-xl border border-border bg-card p-3.5"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-heading text-base font-extrabold text-foreground">
                            {rankLabel}
                          </span>
                          {isTied && (
                            <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-sm font-bold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                              {tDirectPodium("tiedBadge")}
                            </span>
                          )}
                        </div>
                        <ul className="space-y-1.5">
                          {winnersForRank.map((w) => (
                            <li key={`${rankNum}-${w.registration_id}`} className="min-w-0">
                              <p className="truncate text-base font-semibold text-foreground">
                                {w.name}
                              </p>
                              {w.result_note ? (
                                <p className="text-base text-muted-foreground tabular-nums">
                                  {w.result_note}
                                </p>
                              ) : null}
                            </li>
                          ))}
                        </ul>
                      </div>
                    );
                  })}
                </div>
              </section>
            )}

          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card p-4">
            <div className="flex flex-wrap items-center gap-2 text-sm font-semibold text-muted-foreground">
              <span className="rounded-full bg-muted px-2.5 py-1">{activeCategory.entry_type}</span>
              <span className="rounded-full bg-muted px-2.5 py-1">{activeCategory.format}</span>
              {activeCategory.age_group_filter && (
                <span className="rounded-full bg-muted px-2.5 py-1">
                  {activeCategory.age_group_filter}
                </span>
              )}
              <span className="rounded-full bg-muted px-2.5 py-1 tabular-nums">
                {registrations.length} {t("participants")}
              </span>
            </div>

          </div>

          {whoCanJoin === "MEMBERS" && (
            <JoinPanel
              group={activeCategory}
              needsForm={
                activeCategory.entry_type !== "SOLO" ||
                (isCulturalModule && moduleData.kind !== "FUN") ||
                intakePrompts.length > 0 ||
                rulesRequired
              }
              onJoinForm={() => setShowRegForm(true)}
              onChanged={() => loadCategoryData(activeCategory, moduleData)}
              refreshKey={joinKey}
            />
          )}

          {regMessage && (
            <div role="status" className="rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-base font-medium text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300">
              {regMessage}
            </div>
          )}
          {regError && (
            <div role="alert" className="rounded-lg border border-rose-300 bg-rose-50 px-4 py-2.5 text-base font-medium text-rose-700 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-300">
              {regError}
            </div>
          )}

          {showRegForm && (
            <form
              onSubmit={handleSelfRegister}
              className="space-y-4 rounded-xl border border-orange-200 bg-orange-50/40 p-5 dark:border-orange-900 dark:bg-orange-950/20"
            >
              <h3 className="font-heading text-base font-bold">
                {activeCategory.entry_type === "SOLO"
                  ? t("confirmSoloRegistration")
                  : t("registerTeamTitle")}
              </h3>

              {activeCategory.entry_type === "TEAM" && (
                <Link
                  href={`/work/teams/enter/${activeCategory.id}`}
                  className="flex min-h-12 items-center gap-2 rounded-lg border border-primary/40 bg-card px-3 text-base font-semibold text-primary hover:bg-primary/5"
                >
                  <Users className="h-4 w-4" />
                  {tTeams("haveTeam")}
                </Link>
              )}

              {activeCategory.entry_type !== "SOLO" && (
                <div className="space-y-3">
                  <div>
                    <label htmlFor="join-team-name" className="text-base font-semibold text-muted-foreground">
                      {t("teamName")}
                    </label>
                    <input
                      id="join-team-name"
                      type="text"
                      required
                      value={teamName}
                      onChange={(e) => setTeamName(e.target.value)}
                      className="mt-1 min-h-12 w-full rounded-lg border border-border bg-card px-3 text-base"
                    />
                  </div>

                  <div className="space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-base font-semibold text-muted-foreground">
                        {t("teammatesLabel")}
                      </span>
                      <button
                        type="button"
                        onClick={() =>
                          setTeammates((prev) => [
                            ...prev,
                            { member_id: "", guest_name: "", role_label: "" },
                          ])
                        }
                        className="inline-flex min-h-12 items-center gap-1 px-2 text-base font-semibold text-primary"
                      >
                        <Plus className="h-5 w-5" />
                        {t("addTeammate")}
                      </button>
                    </div>
                    {teammates.map((tm, idx) => (
                      <div key={idx} className="grid gap-2 sm:grid-cols-3">
                        <select
                          value={tm.member_id}
                          onChange={(e) =>
                            setTeammates((prev) =>
                              prev.map((row, i) =>
                                i === idx ? { ...row, member_id: e.target.value } : row,
                              ),
                            )
                          }
                          className="min-h-12 min-w-0 rounded-lg border border-border bg-card px-2.5 text-base"
                        >
                          <option value="">{t("typeTeammateNameOption")}</option>
                          {directoryMembers.map((dm) => (
                            <option key={dm.id} value={dm.id}>
                              {dm.full_name}
                            </option>
                          ))}
                        </select>
                        {!tm.member_id && (
                          <input
                            type="text"
                            placeholder={t("teammateNamePlaceholder")}
                            value={tm.guest_name}
                            onChange={(e) =>
                              setTeammates((prev) =>
                                prev.map((row, i) =>
                                  i === idx ? { ...row, guest_name: e.target.value } : row,
                                ),
                              )
                            }
                            className="min-h-12 min-w-0 rounded-lg border border-border bg-card px-2.5 text-base"
                          />
                        )}
                        <div className="flex items-center gap-2">
                          <input
                            type="text"
                            placeholder={t("roleLabelOptional")}
                            value={tm.role_label}
                            onChange={(e) =>
                              setTeammates((prev) =>
                                prev.map((row, i) =>
                                  i === idx ? { ...row, role_label: e.target.value } : row,
                                ),
                              )
                            }
                            className="min-h-12 min-w-0 flex-1 rounded-lg border border-border bg-card px-2.5 text-base"
                          />
                          <button
                            type="button"
                            onClick={() =>
                              setTeammates((prev) => prev.filter((_, i) => i !== idx))
                            }
                            aria-label={t("removeTeammate")}
                            className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg text-muted-foreground hover:text-rose-600"
                          >
                            <Trash2 className="h-5 w-5" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {isCulturalModule && moduleData.kind !== "FUN" && (
                <div>
                  <label htmlFor="join-performance-title" className="text-base font-semibold text-muted-foreground">
                    {tCultural("performanceTitleOptional")}
                  </label>
                  <input
                    id="join-performance-title"
                    type="text"
                    value={performanceTitle}
                    onChange={(e) => setPerformanceTitle(e.target.value)}
                    placeholder={tCultural("titleOrTopicPlaceholder")}
                    maxLength={200}
                    className="mt-1 min-h-12 w-full rounded-lg border border-border bg-card px-3 text-base"
                  />
                </div>
              )}

              <IntakeExtrasFields
                prompts={intakePrompts}
                answers={intakeAnswers}
                onAnswer={(key, value) => setIntakeAnswers((prev) => ({ ...prev, [key]: value }))}
                rulesRequired={rulesRequired}
                rulesText={pickField(locale, moduleData, "rules_declaration_text")}
                rulesAccepted={rulesAccepted}
                onRulesAccepted={setRulesAccepted}
              />

              <button
                type="submit"
                disabled={submittingReg}
                className="min-h-12 rounded-lg bg-primary px-5 py-2 text-base font-semibold text-primary-foreground"
              >
                {submittingReg ? t("submitting") : t("submitRegistration")}
              </button>
            </form>
          )}

          {/* Sub-view Tabs (Participants always first for both sports and cultural activities) */}
          <div role="tablist" className="flex flex-wrap gap-2 border-b border-border pb-2">
            {tabOrder.map((tabKey) => {
              const label =
                tabKey === "participants"
                  ? `${t("tabs.participants")} (${participantCount})`
                  : tabKey === "lineup"
                    ? `${tCultural("tabLineup")} (${performances.length})`
                    : tabKey === "matches"
                      ? `${t("tabs.matches")} (${matches.length})`
                      : t(`tabs.${tabKey}`);
              return (
                <button
                  key={tabKey}
                  type="button"
                  role="tab"
                  aria-selected={activeTab === tabKey}
                  onClick={() => {
                    userPickedTabRef.current = true;
                    setActiveTab(tabKey);
                  }}
                  className={`min-h-12 rounded-lg px-4 text-base font-semibold transition-colors ${
                    activeTab === tabKey
                      ? "bg-primary/10 text-primary"
                      : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {label}
                </button>
              );
            })}
          </div>

          {isCulturalModule && activeTab === "lineup" && (
            <CulturalLineupView
              templateType={moduleData.template_type}
              winnersPublished={Boolean(activeCategory.winners_published)}
              performances={performances}
              callingQueueLocked={Boolean(activeCategory.calling_queue_locked)}
              callingSessionStartsAt={activeCategory.calling_session_starts_at ?? null}
              callingStageLabel={activeCategory.calling_stage_label ?? ""}
              callingStageLabelHi={activeCategory.calling_stage_label_hi ?? ""}
              nowOnStageSlot={nowOnStageSlot ?? activeCategory.now_on_stage_slot ?? null}
              upNextSlot={upNextSlot ?? activeCategory.up_next_slot ?? null}
              villageByRegId={Object.fromEntries(
                registrations.flatMap((r) => {
                  const direct = r.village_unit?.trim();
                  if (direct) return [[r.id, direct] as const];
                  const teamVillages = Array.from(
                    new Set(
                      (r.team_members ?? [])
                        .map((tm) => tm.village_unit?.trim())
                        .filter((v): v is string => Boolean(v)),
                    ),
                  ).join(" · ");
                  return teamVillages ? [[r.id, teamVillages] as const] : [];
                }),
              )}
            />
          )}

          {!isCulturalModule && activeTab === "bracket" && (
            <div className="space-y-3">
              {activeCategory && matches.length > 0 && (
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    href={`/events/${slug}/bracket/${activeCategory.id}`}
                    className="inline-flex min-h-11 items-center rounded-lg border border-border px-4 text-sm font-semibold hover:border-primary"
                  >
                    {t("openBracketPage")}
                  </Link>
                  <ShareButton
                    title={`${pickField(locale, moduleData, "name")} — ${pickField(locale, activeCategory, "name")}`}
                    text={tBracket("shareText", {
                      title: `${pickField(locale, moduleData, "name")} — ${pickField(locale, activeCategory, "name")}`,
                    })}
                    path={`/events/${slug}/bracket/${activeCategory.id}`}
                  />
                  <Link
                    href={`/events/${slug}/bracket/${activeCategory.id}?print=1`}
                    className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-border px-4 text-sm font-semibold hover:border-primary"
                  >
                    <Printer className="h-4 w-4" />
                    {tBracket("print")}
                  </Link>
                </div>
              )}
              <GroupTables
                groups={groupStandings}
                advance={goingThrough(matches, groupStandings.length)}
                innings={moduleData?.template_type === "CRICKET_INNINGS"}
              />
              <BracketTreeDesktop
                matches={treeMatches}
                canScore={canScore}
                isInnings={moduleData?.template_type === "CRICKET_INNINGS"}
                onSelectMatch={(m) => setQuickMatch(m)}
              />
              <BracketTabsMobile
                matches={treeMatches}
                canScore={canScore}
                isInnings={moduleData?.template_type === "CRICKET_INNINGS"}
                onSelectMatch={(m) => setQuickMatch(m)}
              />
            </div>
          )}

          {!isCulturalModule && activeTab === "standings" && (
            <StandingsTable rows={standings} innings={moduleData?.template_type === "CRICKET_INNINGS"} />
          )}

          {!isCulturalModule && activeTab === "matches" && (
            <div className="space-y-3">
              {matches.length === 0 ? (
                <div className="rounded-xl border border-dashed border-border bg-card p-8 text-center text-sm text-muted-foreground">
                  {t("noMatchesYet")}
                </div>
              ) : (
                matches.map((m) => {
                  const summary = String(m.score_payload?.summary ?? "");
                  return (
                    <div
                      key={m.id}
                      className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-border bg-card p-4 shadow-xs"
                    >
                      <div>
                        <div className="text-sm font-semibold text-muted-foreground">
                          {pickField(locale, m, "round_label")}
                          {m.court_or_table ? ` • ${m.court_or_table}` : ""} •{" "}
                          {t(`matchStatus.${m.status}`, { defaultValue: m.status })}
                        </div>
                        <div className="mt-1 text-base font-bold text-foreground">
                          <span className={m.winner_side === "A" ? "text-emerald-600" : ""}>
                            {m.side_a_name}
                          </span>{" "}
                          <span className="text-muted-foreground">vs</span>{" "}
                          <span className={m.winner_side === "B" ? "text-emerald-600" : ""}>
                            {m.side_b_name}
                          </span>
                        </div>
                        {summary && (
                          <div className="mt-1 text-sm font-semibold text-muted-foreground tabular-nums">
                            {summary}
                          </div>
                        )}
                      </div>
                      {/* Spec 018 Part C: the public scorecard of an innings game. */}
                      {moduleData?.template_type === "CRICKET_INNINGS" &&
                        Array.isArray(m.score_payload?.innings) &&
                        (m.score_payload.innings as unknown[]).length > 0 && (
                          <Link
                            href={`/events/${slug}/matches/${m.id}`}
                            className="inline-flex min-h-12 items-center rounded-lg border border-border px-4 text-sm font-semibold hover:border-primary"
                          >
                            {tsc("open")}
                          </Link>
                        )}
                      {Boolean(m.score_payload?.rally_setup) && (
                        <Link
                          href={`/events/${slug}/matches/${m.id}`}
                          className="inline-flex min-h-12 items-center rounded-lg border border-border px-4 text-base font-semibold hover:border-primary"
                        >
                          {tRally("openPublic")}
                        </Link>
                      )}
                      {canScore && !m.score_payload?.bye && (
                        moduleData?.template_type === "CRICKET_INNINGS" ? (
                          <Link
                            href={`/work/scorecard/${m.id}`}
                            className="inline-flex min-h-11 items-center rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground"
                          >
                            {t("scoreMatch")}
                          </Link>
                        ) : (
                          <button
                            type="button"
                            onClick={() => setQuickMatch(m)}
                            className="inline-flex min-h-11 items-center rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground"
                          >
                            {t("scoreMatch")}
                          </button>
                        )
                      )}
                    </div>
                  );
                })
              )}
            </div>
          )}

          {activeTab === "participants" && (
            <div className="space-y-4">
              <div
                className={`flex flex-wrap items-start justify-between gap-3 rounded-xl border p-4 ${
                  isCategoryLocked
                    ? "border-amber-300 bg-amber-50/70 dark:border-amber-800 dark:bg-amber-950/30"
                    : "border-emerald-300 bg-emerald-50/70 dark:border-emerald-800 dark:bg-emerald-950/30"
                }`}
              >
                <div className="flex w-full min-w-0 items-start gap-2 sm:w-auto sm:flex-1">
                  <div className="min-w-0 space-y-1">
                    <h2 className="font-heading text-base font-bold text-foreground">
                      {isCategoryLocked
                        ? t("participantsFirst.lockedTitle")
                        : t("participantsFirst.openTitle")}
                    </h2>
                    <p className="text-base text-muted-foreground">
                      {isCategoryLocked
                        ? t("participantsFirst.lockedBody")
                        : entriesClosed
                          ? t("participantsFirst.closedBody")
                          : t("participantsFirst.openBody")}
                    </p>
                  </div>
                  <InfoTip
                    label={t("participantsFirst.infoLabel")}
                    title={t("participantsFirst.infoTitle")}
                  >
                    <p>{t("participantsFirst.infoBody")}</p>
                  </InfoTip>
                </div>
                {publicIntakeOpen && (
                  <Link
                    href={`/events/${slug}/register?mode=add_events`}
                    className="inline-flex min-h-12 shrink-0 items-center gap-2 rounded-lg border border-primary bg-background px-4 text-base font-semibold text-primary hover:bg-primary/10"
                  >
                    {t(entriesClosed ? "lateOrFix" : "addEventOrFix")}
                  </Link>
                )}
              </div>

              <ParticipantSheet
                festivalSlug={slug}
                moduleSlug={moduleSlug}
                categoryId={activeCategory.id}
                showActivityFilter={false}
                showCategoryFilter={false}
                hideStatusBanner
                onCountsChange={setSheetCounts}
              />
            </div>
          )}

          {!isCulturalModule && (
            <QuickResultSheet
              match={quickMatch}
              allowDraw={activeCategory.format === "ROUND_ROBIN" || activeCategory.format === "MANUAL" || quickMatch?.stage === "GROUP"}
              canClear={quickMatch ? canClearMatch(quickMatch) : true}
              onOpenChange={(open) => !open && setQuickMatch(null)}
              onSaved={() => moduleData && activeCategory && loadCategoryData(activeCategory, moduleData)}
            />
          )}
        </div>
      )}

      <EventFeedbackSection
        festivalSlug={slug}
        moduleId={moduleData.id}
        moduleName={pickField(locale, moduleData, "name")}
      />
    </div>
  );
}

export function ModuleDetailClient() {
  return (
    <Suspense fallback={<div className="h-56 animate-pulse rounded-xl border border-border bg-card" />}>
      <ModuleDetailInner />
    </Suspense>
  );
}
