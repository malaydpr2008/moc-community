"use client";

import {
  apiFetch,
  type ActivityModule,
  type ActivityType,
  type AdminMemberProfile,
  type CategoryDetail,
  type CategoryFormatEnum,
  type EventCategory,
  type FeeBillingBasisEnum,
  type FestivalDetail,
  type IntakePromptChoiceOption,
  type IntakePromptOption,
  type NominationCategoryOption,
  type PaymentModeEnum,
  type TalentNominationListResponse,
} from "@moc-community/api-client";
import {
  ArrowLeft,
  Award,
  CalendarClock,
  Check,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  FileSpreadsheet,
  FileText,
  GitBranch,
  Globe,
  Info,
  ListChecks,
  Lock,
  Mic2,
  Plus,
  Printer,
  Radio,
  Settings,
  Trash2,
  Trophy,
  Users,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { FestivalSiteControls } from "@/components/domain/event-site/festival-site-controls";
import { BracketExcelDialog } from "@/components/domain/events/bracket-excel-dialog";
import { CategoryCombiner } from "@/components/domain/events/category-combiner";
import { CategoryListPanel } from "@/components/domain/events/category-list-panel";
import { EntrySettings } from "@/components/domain/events/entry-settings";
import { EventLifecycleBar } from "@/components/domain/events/event-lifecycle-bar";
import { IntakeRequestsTab } from "@/components/domain/events/intake-requests-tab";
import { PaymentReconciliationPanel } from "@/components/domain/events/payment-reconciliation-panel";
import { QuickPodiumPanel } from "@/components/domain/events/quick-podium-panel";
import { QuickResultSheet } from "@/components/domain/events/quick-result-sheet";
import { RegistrationExcelPanel } from "@/components/domain/events/registration-excel-panel";
import { ReadyPanel } from "@/components/domain/events/ready-panel";
import { ScheduleLiveTab } from "@/components/domain/events/schedule-live-tab";
import { useReplyError } from "@/components/domain/events/use-reply-error";
import { RallySettings } from "@/components/domain/events/rally-settings";
import { VerificationSummaryPanel } from "@/components/domain/events/verification-summary-panel";
import { useSync } from "@/components/domain/sync-provider";
import { fetchFestivalRequests, fetchVerificationSummary } from "@/lib/events/intake-api";
import {
  fetchFestivalEditSuggestions,
  fetchFestivalIdentityClaims,
  fetchFestivalPaymentReceipts,
} from "@/lib/events/sheet-api";
import { manageScope } from "@/lib/roles";
import {
  downloadBracketsExcel,
  downloadRegistrationsExcel,
  setModuleLiveStatus,
  type ActivityLiveStatus,
} from "@/lib/events/ops-api";
import { enqueueModuleLiveStatus } from "@/lib/offline/sync-client";
import { Link, useRouter } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { sideName } from "@/lib/draw";
import { toLocalInput, type EntryPerson } from "@/lib/entries";
import {
  createFestivalModule,
  deleteModule,
  fetchCategoryDetail,
  fetchDraw,
  fetchFestivalDetail,
  fetchLibrary,
  updateCategory,
  updateFestival,
} from "@/lib/events/api";
import { lastDay } from "@/lib/events/games-setup";
import { localDb, type LocalMatchRecord } from "@/lib/offline/db";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

type ManagerTab = "details" | "lists" | "requests" | "brackets" | "schedule" | "winners";

const TABS: ManagerTab[] = ["details", "lists", "requests", "brackets", "schedule", "winners"];

function clampTab(raw: string | null): ManagerTab {
  if (
    raw === "details" ||
    raw === "lists" ||
    raw === "requests" ||
    raw === "brackets" ||
    raw === "schedule" ||
    raw === "winners"
  )
    return raw;
  return "lists";
}

function isStageTemplate(templateType: string | undefined): boolean {
  return templateType === "JUDGE_RUBRIC" || templateType === "PARTICIPATION";
}

/**
 * Spec 022 US5 / FR-011: unified 6-tab Event Manager replacing the fragmented
 * dashboard + 1,710-line legacy /work/festivals page.
 */
export function EventManager({ slug }: { slug: string }) {
  const t = useTranslations("eventManager");
  const tAct = useTranslations("eventManager.activitySettings");
  const tExcel = useTranslations("bracketExcel");
  const tRegExcel = useTranslations("registrationExcel");
  const tLive = useTranslations("live");
  const tDirectPodium = useTranslations("directPodium");
  const replyError = useReplyError();
  const tQueue = useTranslations("callingQueue");
  const locale = useLocale();
  const router = useRouter();
  const search = useSearchParams();
  const { isOnline, refreshLocalState } = useSync();
  const { session } = useAuth();
  const tab = clampTab(search.get("tab"));

  const [festival, setFestival] = useState<FestivalDetail | null | undefined>(undefined);
  const [libraryGames, setLibraryGames] = useState<ActivityType[]>([]);
  const [people, setPeople] = useState<EntryPerson[]>([]);
  const [selectedModId, setSelectedModId] = useState<string>("");
  const [selectedCatId, setSelectedCatId] = useState<string>("");
  const [catDetail, setCatDetail] = useState<CategoryDetail | null>(null);
  const [drawLocked, setDrawLocked] = useState(false);
  const loadCategorySeqRef = useRef(0);
  const handledCategoryHashRef = useRef<string | null>(null);
  const pendingScrollCatIdRef = useRef<string | null>(null);
  const [addingGameOpen, setAddingGameOpen] = useState(false);
  const [confirmRemoveGame, setConfirmRemoveGame] = useState<ActivityModule | null>(null);
  const [quickMatch, setQuickMatch] = useState<LocalMatchRecord | null>(null);
  const [waitingCount, setWaitingCount] = useState(0);
  const [pendingEditsCount, setPendingEditsCount] = useState(0);
  const [pendingClaimsCount, setPendingClaimsCount] = useState(0);
  const [pendingReceiptsCount, setPendingReceiptsCount] = useState(0);
  const [pendingNominationsCount, setPendingNominationsCount] = useState(0);
  const [receiptsRefreshKey, setReceiptsRefreshKey] = useState(0);
  const [reconciliationRefreshKey, setReconciliationRefreshKey] = useState(0);
  const [unpairedCount, setUnpairedCount] = useState(0);
  const [verifyOpen, setVerifyOpen] = useState(false);
  const [exportBusy, setExportBusy] = useState<"public" | "staff" | "brackets" | null>(null);
  const [bracketExcelOpen, setBracketExcelOpen] = useState(false);
  const [excelPanelOpen, setExcelPanelOpen] = useState(() => search.get("excel") === "1");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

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
          is_current: Boolean(localFest.is_current),
          phase: localFest.status,
          status: localFest.status as FestivalDetail["status"],
          event_type: localFest.event_type ?? null,
          who_can_join: localFest.who_can_join,
          public_intake_open: localFest.public_intake_open,
          entries_open_at: localFest.entries_open_at,
          entries_close_at: localFest.entries_close_at,
          max_sports_per_person: localFest.max_sports_per_person,
          max_cultural_per_person: localFest.max_cultural_per_person,
          max_total_per_person: localFest.max_total_per_person,
          confirm_billing_basis_change: false,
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
            registrations_count: lm.registrations_count ?? 0,
            has_existing_scores: false,
            categories: [],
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
        const rawReceipts = window.localStorage.getItem(`moc_pending_receipts_count:${slug}`);
        if (rawReceipts != null && /^\d+$/.test(rawReceipts)) {
          setPendingReceiptsCount(Number(rawReceipts));
        }
      } catch {
        // Ignore storage errors.
      }
      setSelectedModId((prev) => {
        if (prev && localMods.some((m) => m.id === prev)) return prev;
        return prev || localMods[0]?.id || "";
      });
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
    const [claimsRes, receiptsRes, nomsRes] = await Promise.all([
      fetchFestivalIdentityClaims(slug, { status: "PENDING" }).catch(() => null),
      fetchFestivalPaymentReceipts(slug, { status: "PENDING" }).catch(() => null),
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
    if (receiptsRes && receiptsRes.ok && receiptsRes.data) {
      const nextReceipts = receiptsRes.data.counts.pending;
      setPendingReceiptsCount(nextReceipts);
      try {
        window.localStorage.setItem(`moc_pending_receipts_count:${slug}`, String(nextReceipts));
      } catch {
        // Ignore storage errors.
      }
    }
    if (nomsRes && nomsRes.ok && nomsRes.data) {
      setPendingNominationsCount(nomsRes.data.counts.pending);
    }
  }, [isOnline, slug]);

  const loadFestival = useCallback(async () => {
    if (isOnline) {
      const res = await fetchFestivalDetail(slug).catch(() => null);
      if (res && res.ok && res.data) {
        setFestival(res.data);
        void cacheFestivalLocal(res.data);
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
        setSelectedModId((prev) => {
          if (prev && res.data!.modules.some((m) => m.id === prev)) return prev;
          return res.data!.modules[0]?.id ?? "";
        });
        return;
      }
      if (res && (res.status === 404 || res.status === 403 || res.status === 401)) {
        setFestival(null);
        return;
      }
    }
    await applyLocalFestivalFallback();
  }, [
    isOnline,
    slug,
    cacheFestivalLocal,
    applyLocalFestivalFallback,
    refreshPendingEditsCount,
    refreshPendingExtraCounts,
  ]);

  useEffect(() => {
    void loadFestival();
    void fetchLibrary<ActivityType>("activities").then((r) => r.ok && r.data && setLibraryGames(r.data));
    void apiFetch<AdminMemberProfile[]>("/api/v1/members/").then((r) => {
      if (r.ok && r.data) {
        setPeople(
          r.data.map((m) => ({
            id: m.id,
            full_name: m.full_name,
            phone: m.phone ?? "",
            date_of_birth: m.date_of_birth ?? null,
            approx_age: m.approx_age ?? null,
            village_unit: m.village_unit ?? "",
            gender: m.gender ?? "",
            age_group: m.age_group ?? "",
          })),
        );
      }
    });
  }, [loadFestival]);

  const handleEditCountsChange = useCallback(
    (c: { pending: number; approved: number; rejected: number }) => {
      setPendingEditsCount(c.pending);
      try {
        window.localStorage.setItem(`moc_pending_edits_count:${slug}`, String(c.pending));
      } catch {
        // Ignore storage errors.
      }
    },
    [slug],
  );

  const handleClaimCountsChange = useCallback(
    (c: { pending: number; approved: number; rejected: number }) => {
      setPendingClaimsCount(c.pending);
      try {
        window.localStorage.setItem(`moc_pending_claims_count:${slug}`, String(c.pending));
      } catch {
        // Ignore storage errors.
      }
    },
    [slug],
  );

  const handleReceiptCountsChange = useCallback(
    (c: { pending: number; verified: number; rejected: number }) => {
      setPendingReceiptsCount(c.pending);
      try {
        window.localStorage.setItem(`moc_pending_receipts_count:${slug}`, String(c.pending));
      } catch {
        // Ignore storage errors.
      }
    },
    [slug],
  );

  const handleNominationCountsChange = useCallback(
    (c: {
      pending: number;
      shortlisted: number;
      approved: number;
      rejected: number;
      published: number;
    }) => {
      setPendingNominationsCount(c.pending);
    },
    [],
  );

  const handleReceiptMutated = useCallback(() => {
    setReconciliationRefreshKey((k) => k + 1);
  }, []);

  const handleReconciliationMutated = useCallback(() => {
    void refreshPendingExtraCounts();
    setReceiptsRefreshKey((k) => k + 1);
  }, [refreshPendingExtraCounts]);

  const canOverrideCap = useMemo(() => {
    if (session.is_global_admin) return true;
    const scope = manageScope(session.profile?.roles);
    return scope.all || (festival ? scope.eventIds.includes(festival.id) : false);
  }, [session.is_global_admin, session.profile?.roles, festival]);

  const canReviewIntake = useMemo(() => {
    if (canOverrideCap) return true;
    return (session.profile?.roles ?? []).some(
      (r) => r.role === "MEMBER_MANAGER" && !r.scope_festival_id && !r.scope_module_id,
    );
  }, [canOverrideCap, session.profile?.roles]);

  const totalRequestsBadge =
    waitingCount +
    pendingEditsCount +
    pendingClaimsCount +
    pendingReceiptsCount +
    pendingNominationsCount;

  const modules = useMemo(() => festival?.modules ?? [], [festival]);
  const activeModule = useMemo(
    () => modules.find((m) => m.id === selectedModId) ?? modules[0] ?? null,
    [modules, selectedModId],
  );
  const categories = useMemo(() => activeModule?.categories ?? [], [activeModule]);

  useEffect(() => {
    setSelectedCatId((prev) => {
      if (prev && categories.some((c) => c.id === prev)) return prev;
      return categories[0]?.id ?? "";
    });
  }, [categories]);

  const activeCategory: EventCategory | null = useMemo(
    () => categories.find((c) => c.id === selectedCatId) ?? categories[0] ?? null,
    [categories, selectedCatId],
  );

  useEffect(() => {
    setDrawLocked(false);
  }, [activeCategory?.id]);

  const loadCategory = useCallback(async () => {
    const seq = ++loadCategorySeqRef.current;
    if (!activeCategory) {
      setCatDetail(null);
      setDrawLocked(false);
      return;
    }
    setDrawLocked(false);
    const stageOnly = isStageTemplate(activeModule?.template_type);
    const [res, drawRes] = await Promise.all([
      fetchCategoryDetail(activeCategory.id),
      stageOnly ? Promise.resolve(null) : fetchDraw(activeCategory.id).catch(() => null),
    ]);
    if (seq !== loadCategorySeqRef.current) return;
    if (res.ok && res.data) setCatDetail(res.data);
    if (drawRes && drawRes.ok && drawRes.data) {
      setDrawLocked(
        Boolean(drawRes.data.draw?.state === "LOCKED" || drawRes.data.started),
      );
    } else {
      setDrawLocked(false);
    }
  }, [activeCategory, activeModule?.template_type]);

  useEffect(() => {
    if (search.get("excel") === "1") setExcelPanelOpen(true);
    if (typeof window !== "undefined") {
      const hash = window.location.hash;
      if (hash === "#registration-excel") setExcelPanelOpen(true);
      if (
        hash.startsWith("#category-") &&
        festival &&
        handledCategoryHashRef.current !== hash
      ) {
        const targetCatId = hash.slice("#category-".length);
        for (const mod of festival.modules) {
          if (mod.categories.some((c) => c.id === targetCatId)) {
            handledCategoryHashRef.current = hash;
            pendingScrollCatIdRef.current = targetCatId;
            setSelectedModId(mod.id);
            setSelectedCatId(targetCatId);
            if (tab !== "lists") {
              router.replace(`/work/events/${slug}?tab=lists`);
            }
            break;
          }
        }
      }
    }
  }, [search, festival, tab, slug, router]);

  useEffect(() => {
    if (
      pendingScrollCatIdRef.current &&
      tab === "lists" &&
      activeCategory?.id === pendingScrollCatIdRef.current
    ) {
      const targetId = pendingScrollCatIdRef.current;
      pendingScrollCatIdRef.current = null;
      window.requestAnimationFrame(() => {
        document.getElementById(`category-${targetId}`)?.scrollIntoView({ behavior: "smooth" });
      });
    }
  }, [tab, activeCategory?.id]);

  useEffect(() => {
    if (tab === "brackets") void loadCategory();
  }, [tab, loadCategory]);

  const switchTab = (next: ManagerTab) => {
    setError(null);
    setNotice(null);
    router.replace(`/work/events/${slug}?tab=${next}`);
  };

  const handleExportExcel = async (mode: "public" | "staff") => {
    setExportBusy(mode);
    setError(null);
    setNotice(null);
    try {
      const res = await downloadRegistrationsExcel(slug, mode);
      if (!res.ok) {
        if (res.status === 401) setError(t("exportExcelUnauthorized"));
        else if (res.status === 403) setError(t("exportExcelForbidden"));
        else setError(t("exportExcelFailed"));
        return;
      }
      setNotice(t("exportExcelDone"));
    } catch {
      setError(t("exportExcelFailed"));
    } finally {
      setExportBusy(null);
    }
  };

  const handleExportAllBrackets = async () => {
    setExportBusy("brackets");
    setError(null);
    setNotice(null);
    try {
      const res = await downloadBracketsExcel(slug);
      if (!res.ok) {
        if (res.status === 401) setError(tExcel("downloadUnauthorized"));
        else if (res.status === 403) setError(tExcel("downloadForbidden"));
        else setError(tExcel("exportFailed"));
        return;
      }
      setNotice(tExcel("exportDone"));
    } catch {
      setError(tExcel("exportFailed"));
    } finally {
      setExportBusy(null);
    }
  };

  const handleToggleModuleLive = async (
    mod: ActivityModule & { live_status?: ActivityLiveStatus; version?: number },
    nextStatus: ActivityLiveStatus,
  ) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    if (!isOnline) {
      try {
        const existingMod = await localDb.modules.get(mod.id).catch(() => undefined);
        if (!existingMod) {
          await localDb.modules.put({
            id: mod.id,
            festival_id: mod.festival_id,
            name: mod.name ?? "",
            name_hi: mod.name_hi,
            slug: mod.slug ?? "",
            kind: mod.kind ?? "",
            entry_kind: mod.entry_kind,
            template_type: mod.template_type ?? "",
            template_config:
              mod.template_config && typeof mod.template_config === "object"
                ? (mod.template_config as Record<string, unknown>)
                : {},
            live_status: mod.live_status ?? "UPCOMING",
            version: mod.version ?? 0,
            updated_at: new Date().toISOString(),
          });
        }
        await enqueueModuleLiveStatus({
          moduleId: mod.id,
          baseVersion: existingMod?.version ?? mod.version ?? 0,
          liveStatus: nextStatus,
          summary: `${pickField(locale, mod, "name")}: ${nextStatus}`,
        });
        await refreshLocalState();
        setNotice(tLive("liveStatusQueued"));
        await loadFestival();
      } catch {
        setError(tLive("liveStatusFailed"));
      } finally {
        setBusy(false);
      }
      return;
    }
    const res = await setModuleLiveStatus(mod.id, nextStatus, mod.version);
    setBusy(false);
    if (!res.ok) {
      setError(tLive("liveStatusFailed"));
      return;
    }
    setNotice(tLive("liveStatusUpdated"));
    await loadFestival();
  };

  const handleTogglePublish = async () => {
    if (!festival) return;
    setBusy(true);
    setError(null);
    const nextPub = !festival.is_published;
    const res = await updateFestival(slug, {
      is_published: nextPub,
      status: nextPub ? "OPEN_FOR_REGISTRATION" : "DRAFT",
      public_intake_open: nextPub,
      setup_step: 0,
    });
    setBusy(false);
    if (!res.ok) {
      setError(
        res.errorBody?.code === "not_ready_to_open" ? t("notReady") : res.error || t("saveError"),
      );
      return;
    }
    setNotice(nextPub ? t("publishedNote") : t("unpublishedNote"));
    await loadFestival();
  };

  const handleAddGame = async (game: ActivityType) => {
    setBusy(true);
    setError(null);
    const res = await createFestivalModule(slug, { activity_type_id: game.id });
    setBusy(false);
    if (!res.ok || !res.data) {
      setError(res.error || t("saveError"));
      return;
    }
    setAddingGameOpen(false);
    setSelectedModId(res.data.id);
    setNotice(t("gameAdded", { name: pickField(locale, game, "name") }));
    await loadFestival();
  };

  const handleRemoveGame = async (mod: ActivityModule) => {
    setConfirmRemoveGame(null);
    setBusy(true);
    setError(null);
    const res = await deleteModule(mod.id);
    setBusy(false);
    if (!res.ok) {
      if (res.errorBody?.code === "has_payments") setError(t("removeGamePaymentsError"));
      else setError(t(res.status === 409 ? "removeGameError" : "saveError"));
      return;
    }
    setNotice(t("gameRemoved", { name: pickField(locale, mod, "name") }));
    await loadFestival();
  };

  if (festival === undefined) {
    return <div className="h-56 animate-pulse rounded-2xl bg-muted" />;
  }
  if (festival === null) {
    return (
      <div className="rounded-xl border border-border bg-card p-6 text-center">
        <p className="text-base text-muted-foreground">{t("notFound")}</p>
        <Link href="/work/events" className="mt-3 inline-flex text-sm font-semibold text-primary">
          {t("backToEvents")}
        </Link>
      </div>
    );
  }

  const existingActivityTypeIds = new Set(
    modules.map((m) => m.activity_type_id).filter((id): id is string => Boolean(id)),
  );
  const availableGames = libraryGames.filter((g) => !existingActivityTypeIds.has(g.id));

  const existingSignatures = new Set(
    categories.map((c) => c.module_signature).filter((s): s is string => Boolean(s)),
  );
  const existingBySignature = new Map(
    categories
      .filter((c) => Boolean(c.module_signature))
      .map((c) => [
        c.module_signature!,
        {
          id: c.id,
          name: c.name ?? "",
          name_hi: c.name_hi ?? "",
          registrations_count: c.registrations_count ?? 0,
        },
      ]),
  );
  const existingNames = new Set(
    categories.map((c) => (c.name ?? "").trim().toLowerCase()).filter(Boolean),
  );
  const existingNamesHi = new Set(
    categories.map((c) => (c.name_hi ?? "").trim().toLowerCase()).filter(Boolean),
  );

  const matches = ((catDetail?.matches ?? []) as unknown as LocalMatchRecord[]).filter(
    (m) => !m.score_payload?.bye,
  );
  const matchById = new Map(matches.map((m) => [m.id, m]));
  const canClearMatch = (m: LocalMatchRecord): boolean => {
    if (!m.next_match_id) return true;
    const next = matchById.get(m.next_match_id);
    if (!next) return true;
    return next.status === "SCHEDULED";
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6 pb-8">
      <Link
        href="/work/events"
        className="inline-flex min-h-12 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground print:hidden"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("backToEvents")}
      </Link>

      {/* Event Manager Header */}
      <header className="flex flex-wrap items-start justify-between gap-3 rounded-2xl border border-border bg-card p-4 sm:p-5 print:hidden">
        <div className="min-w-0">
          <span
            className={cn(
              "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-sm font-bold",
              festival.is_published
                ? "bg-emerald-100 text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
                : "bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200",
            )}
          >
            {festival.is_published ? <Globe className="h-3.5 w-3.5" /> : <Lock className="h-3.5 w-3.5" />}
            {festival.is_published ? t("published") : t("draft")}
          </span>
          <h1 className="mt-1.5 font-heading text-2xl font-extrabold tracking-tight">
            {pickField(locale, festival, "title")}
          </h1>
          {festival.start_date && (
            <p className="text-sm text-muted-foreground">
              {festival.start_date}
              {festival.end_date && festival.end_date !== festival.start_date
                ? ` – ${festival.end_date}`
                : ""}
            </p>
          )}
        </div>

        <div className="flex flex-wrap gap-2">
          <Link
            href={`/work/events/${slug}/paperwork`}
            className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-primary bg-primary/10 px-4 text-base font-bold text-primary hover:bg-primary/15"
          >
            <Printer className="h-4 w-4 shrink-0" aria-hidden="true" />
            {tAct("printPaperworkPack")}
          </Link>
          <Link
            href={`/work/events/${slug}/games`}
            className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border bg-background px-4 text-base font-semibold hover:border-primary"
          >
            <ListChecks className="h-4 w-4 shrink-0" aria-hidden="true" />
            {t("gamesSetupLink")}
          </Link>
          {canReviewIntake && (
            <Link
              href={`/work/events/${slug}/invoices`}
              className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border bg-background px-4 text-base font-semibold hover:border-primary"
            >
              <FileText className="h-4 w-4 shrink-0" aria-hidden="true" />
              {t("invoicesLink")}
            </Link>
          )}
          {canReviewIntake && (
            <Link
              href={`/work/events/${slug}/people`}
              className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border bg-background px-4 text-base font-semibold hover:border-primary"
            >
              <Users className="h-4 w-4 shrink-0" aria-hidden="true" />
              {t("peopleLink")}
            </Link>
          )}
          <button
            type="button"
            onClick={() => setVerifyOpen((v) => !v)}
            className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border bg-background px-4 text-sm font-semibold hover:border-primary"
          >
            <Printer className="h-4 w-4" />
            {t("verifySummary")}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleTogglePublish()}
            className={cn(
              "inline-flex min-h-12 items-center gap-2 rounded-lg px-4 text-sm font-bold disabled:opacity-50",
              festival.is_published
                ? "border border-border bg-background text-foreground"
                : "bg-primary text-primary-foreground",
            )}
          >
            {festival.is_published ? t("unpublish") : t("publish")}
          </button>
          <Link
            href={`/events/${slug}`}
            className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border bg-background px-4 text-sm font-semibold hover:border-primary"
          >
            <ExternalLink className="h-4 w-4" />
            {t("viewPublic")}
          </Link>
        </div>
      </header>

      {/* Spec 024 (T020): Unified 5-stage Event Lifecycle Bar */}
      <EventLifecycleBar
        festival={festival}
        waitingCount={waitingCount}
        unpairedCount={unpairedCount}
        onChanged={async (msg, err) => {
          if (msg) setNotice(msg);
          if (err) setError(err);
          await loadFestival();
        }}
        onJumpTab={(next) => switchTab(next)}
      />

      {!["LIVE", "COMPLETED", "ARCHIVED"].includes(festival.status ?? "") && (
        <ReadyPanel slug={slug} refreshKey={festival} />
      )}

      {/* Spec 025 (T026): Collapsible Registration Excel Import & Export Panel */}
      <section
        id="registration-excel"
        className="rounded-2xl border border-border bg-card print:hidden"
      >
        <button
          type="button"
          aria-expanded={excelPanelOpen}
          onClick={() => setExcelPanelOpen((v) => !v)}
          className="flex min-h-14 w-full items-center justify-between gap-3 px-4 py-3 text-left sm:px-5"
        >
          <span className="flex min-w-0 items-center gap-2.5">
            <FileSpreadsheet className="h-5 w-5 shrink-0 text-emerald-600" aria-hidden="true" />
            <span className="min-w-0">
              <span className="block font-heading text-base font-bold sm:text-lg">
                {tRegExcel("title")}
              </span>
              <span className="block text-sm text-muted-foreground sm:text-base">
                {tRegExcel("subtitle")}
              </span>
            </span>
          </span>
          {excelPanelOpen ? (
            <ChevronUp className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
          ) : (
            <ChevronDown className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
          )}
        </button>
        {excelPanelOpen && (
          <div className="border-t border-border p-4 sm:p-5">
            <RegistrationExcelPanel
              festivalSlug={slug}
              modules={modules}
              onImported={loadFestival}
              onSelectCategory={(catId, modId) => {
                if (modId) setSelectedModId(modId);
                else {
                  const found = modules.find((m) => m.categories.some((c) => c.id === catId));
                  if (found) setSelectedModId(found.id);
                }
                setSelectedCatId(catId);
                setExcelPanelOpen(false);
                if (tab !== "lists") switchTab("lists");
                window.setTimeout(() => {
                  document.getElementById(`category-${catId}`)?.scrollIntoView({ behavior: "smooth" });
                }, 120);
              }}
            />
          </div>
        )}
      </section>

      {/* 6 Ordered Tabs: Details → Lists → Requests → Draws & Results → Schedule & Live → Winners */}
      <nav aria-label={t("tabsLabel")} className="grid grid-cols-2 gap-1 rounded-xl bg-muted p-1 sm:grid-cols-3 lg:grid-cols-6 print:hidden">
        {TABS.map((k) => {
          const Icon =
            k === "details"
              ? Settings
              : k === "lists"
                ? ListChecks
                : k === "requests"
                  ? Award
                  : k === "brackets"
                    ? GitBranch
                    : k === "schedule"
                      ? CalendarClock
                      : Trophy;
          return (
            <button
              key={k}
              type="button"
              aria-current={tab === k ? "page" : undefined}
              onClick={() => switchTab(k)}
              className={cn(
                "flex min-h-12 items-center justify-center gap-2 rounded-lg px-3 text-sm font-bold transition-colors",
                tab === k ? "bg-background text-foreground shadow-xs" : "text-muted-foreground hover:text-foreground",
              )}
            >
              <Icon className="h-4 w-4 shrink-0" />
              {k === "requests"
                ? `${t("tab.requests")}${totalRequestsBadge ? ` (${totalRequestsBadge})` : ""}`
                : t(`tab.${k}`)}
            </button>
          );
        })}
      </nav>

      {error && (
        <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 text-sm font-semibold text-destructive print:hidden">
          {error}
        </p>
      )}
      {notice && (
        <p role="status" className="rounded-lg bg-emerald-100 px-3 py-2 text-sm font-semibold text-emerald-900 print:hidden dark:bg-emerald-950/60 dark:text-emerald-200">
          {notice}
        </p>
      )}

      {/* TAB 1: DETAILS */}
      {tab === "details" && (
        <div className={cn("space-y-6 rounded-2xl border border-border bg-card p-4 sm:p-5", verifyOpen && "print:hidden")}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-heading text-lg font-bold">{t("detailsTitle")}</h2>
            <Link
              href={`/events/${slug}/info`}
              className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-background px-4 text-sm font-semibold hover:border-primary"
            >
              <Info className="h-4 w-4" />
              {t("editInfoAndNotices")}
            </Link>
          </div>

          <FestivalSiteControls
            festival={festival}
            onChanged={async (msg, err) => {
              if (msg) setNotice(msg);
              if (err) setError(err);
              await loadFestival();
            }}
          />

          <div className="border-t border-border pt-4">
            <EntrySettings
              festival={festival}
              onChanged={async (msg, err) => {
                if (msg) setNotice(msg);
                if (err) setError(err);
                await loadFestival();
              }}
            />
          </div>

          <div className="border-t border-border pt-4">
            <FestivalFeeSettingsSection
              festival={festival}
              slug={slug}
              locale={locale}
              onSaved={async () => {
                await loadFestival();
              }}
            />
          </div>

          <div className="border-t border-border pt-4">
            <FestivalNominationSettingsSection
              festival={festival}
              slug={slug}
              onSaved={async () => {
                await loadFestival();
              }}
            />
          </div>
        </div>
      )}

      {/* TAB 2: LISTS (Modular Category Builder + Participant Lists) */}
      {tab === "lists" && (
        <div className={cn("space-y-5", verifyOpen && "print:hidden")}>
          {/* Games selector bar */}
          <div className="space-y-3 rounded-2xl border border-border bg-card p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-heading text-lg font-bold">{t("gamesTitle")}</h2>
              <button
                type="button"
                onClick={() => setAddingGameOpen((v) => !v)}
                className="inline-flex min-h-12 items-center gap-1.5 rounded-lg bg-primary px-4 text-sm font-bold text-primary-foreground"
              >
                <Plus className="h-4 w-4" />
                {t("addGame")}
              </button>
            </div>

            <div className="space-y-2 rounded-xl border border-border bg-muted/20 p-3">
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={exportBusy !== null}
                  onClick={() => void handleExportExcel("public")}
                  className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-background px-4 text-sm font-semibold hover:border-primary disabled:opacity-60"
                >
                  <FileSpreadsheet className="h-4 w-4 shrink-0" aria-hidden="true" />
                  {exportBusy === "public" ? t("exportExcelDownloading") : t("exportExcelPublic")}
                </button>
                <button
                  type="button"
                  disabled={exportBusy !== null}
                  onClick={() => void handleExportExcel("staff")}
                  className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-background px-4 text-sm font-semibold hover:border-primary disabled:opacity-60"
                >
                  <FileSpreadsheet className="h-4 w-4 shrink-0" aria-hidden="true" />
                  {exportBusy === "staff" ? t("exportExcelDownloading") : t("exportExcelStaff")}
                </button>
                <Link
                  href={`/work/events/${slug}/paperwork`}
                  className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-primary bg-primary/10 px-4 text-base font-bold text-primary hover:bg-primary/15"
                >
                  <Printer className="h-4 w-4 shrink-0" aria-hidden="true" />
                  {tAct("printPaperworkPack")}
                </Link>
                <Link
                  href={`/events/${slug}/participants/print`}
                  className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-background px-4 text-base font-semibold hover:border-primary"
                >
                  <Printer className="h-4 w-4 shrink-0" aria-hidden="true" />
                  {tAct("printVerificationList")}
                </Link>
                <Link
                  href={`/work/events/${slug}/print-checkin`}
                  className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-background px-4 text-base font-semibold hover:border-primary"
                >
                  <Printer className="h-4 w-4 shrink-0" aria-hidden="true" />
                  {tAct("printCheckInSheet")}
                </Link>
                {canReviewIntake ? (
                  <Link
                    href={`/work/events/${slug}/print-fee-register`}
                    className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-background px-4 text-base font-semibold hover:border-primary"
                  >
                    <Printer className="h-4 w-4 shrink-0" aria-hidden="true" />
                    {tAct("printFeeVerificationRegister")}
                  </Link>
                ) : null}
              </div>
              <p className="text-sm text-muted-foreground">{t("exportExcelPublicHint")}</p>
            </div>

            {addingGameOpen && (
              <div className="space-y-2 rounded-xl border border-primary/30 bg-primary/5 p-3">
                <p className="text-sm font-semibold">{t("pickGameHint")}</p>
                {availableGames.length === 0 ? (
                  <p className="text-sm text-muted-foreground">{t("allGamesAdded")}</p>
                ) : (
                  <div className="flex flex-wrap gap-2">
                    {availableGames.map((g) => (
                      <button
                        key={g.id}
                        type="button"
                        disabled={busy}
                        onClick={() => void handleAddGame(g)}
                        className="inline-flex min-h-12 items-center gap-1.5 rounded-full border border-border bg-card px-4 text-sm font-semibold hover:border-primary"
                      >
                        {g.icon && <span aria-hidden>{g.icon}</span>}
                        {pickField(locale, g, "name")}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}

            {modules.length === 0 ? (
              <p className="rounded-xl border border-dashed border-border p-5 text-center text-base text-muted-foreground">
                {t("noGamesYet")}
              </p>
            ) : (
              <div className="flex flex-wrap items-center gap-2">
                {modules.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setSelectedModId(m.id)}
                    className={cn(
                      "min-h-12 rounded-full px-4 text-sm font-bold transition-colors",
                      m.id === activeModule?.id
                        ? "bg-primary text-primary-foreground"
                        : "border border-border bg-background hover:border-primary",
                    )}
                  >
                    {pickField(locale, m, "name")} ({m.categories?.length ?? 0})
                  </button>
                ))}
                {activeModule && (
                  <button
                    type="button"
                    onClick={() => setConfirmRemoveGame(activeModule)}
                    aria-label={t("removeGame", { name: pickField(locale, activeModule, "name") })}
                    className="ml-auto inline-flex min-h-12 items-center gap-1 rounded-lg border border-border px-3 text-sm font-semibold text-muted-foreground hover:border-destructive hover:text-destructive"
                  >
                    <Trash2 className="h-4 w-4" />
                    {t("removeGameShort")}
                  </button>
                )}
              </div>
            )}
            {activeModule && (
              <RallySettings game={activeModule} name={pickField(locale, activeModule, "name")} onSaved={loadFestival} />
            )}
          </div>

          {activeModule && (
            <>
              <CategoryCombiner
                key={activeModule.id}
                moduleId={activeModule.id}
                gameName={pickField(locale, activeModule, "name")}
                existingSignatures={existingSignatures}
                existingBySignature={existingBySignature}
                existingNames={existingNames}
                existingNamesHi={existingNamesHi}
                fallbackEntryType={activeModule.entry_kind || "SOLO"}
                onCreated={loadFestival}
              />

              {categories.length > 0 && (
                <div className="space-y-4">
                  <div className="flex flex-wrap gap-2">
                    {categories.map((c) => (
                      <button
                        key={c.id}
                        type="button"
                        onClick={() => setSelectedCatId(c.id)}
                        className={cn(
                          "min-h-12 rounded-full px-4 text-sm font-semibold",
                          c.id === activeCategory?.id
                            ? "bg-foreground text-background"
                            : "border border-border bg-card hover:border-primary",
                        )}
                      >
                        {pickField(locale, c, "name")} ({c.registrations_count ?? 0})
                      </button>
                    ))}
                  </div>

                  {activeCategory && (
                    <div id={`category-${activeCategory.id}`}>
                      <CategoryListPanel
                        key={activeCategory.id}
                        eventSlug={slug}
                        festivalId={festival.id}
                        category={activeCategory}
                        people={people}
                        eventStartDate={festival.start_date ?? null}
                        isStageOnly={isStageTemplate(activeModule.template_type)}
                        onChanged={loadFestival}
                      />
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      )}

      {/* TAB: REQUESTS (Spec 023 pre-reg + Spec 026 edits + Spec 027 claims & payment receipts) */}
      {tab === "requests" && (
        <div className={cn("space-y-6", verifyOpen && "print:hidden")}>
          <IntakeRequestsTab
            festivalId={festival.id}
            slug={slug}
            canOverrideCap={canOverrideCap}
            pendingEditsCount={pendingEditsCount}
            pendingClaimsCount={pendingClaimsCount}
            pendingReceiptsCount={pendingReceiptsCount}
            pendingNominationsCount={pendingNominationsCount}
            onChanged={(c) => setWaitingCount(c.waiting)}
            onEditCountsChange={handleEditCountsChange}
            onClaimCountsChange={handleClaimCountsChange}
            onReceiptCountsChange={handleReceiptCountsChange}
            onNominationCountsChange={handleNominationCountsChange}
            onRefreshEditsCount={refreshPendingEditsCount}
            onRefreshExtraCounts={refreshPendingExtraCounts}
            receiptsRefreshKey={receiptsRefreshKey}
            onReceiptMutated={handleReceiptMutated}
          />
          {canOverrideCap ? (
            <PaymentReconciliationPanel
              festivalSlug={slug}
              refreshKey={reconciliationRefreshKey}
              onMutated={handleReconciliationMutated}
            />
          ) : null}
        </div>
      )}

      {/* Verification Summary drawer/panel */}
      {verifyOpen && (
        <section className="space-y-4 rounded-2xl border border-primary/40 bg-card p-4 sm:p-5">
          <div className="flex items-center justify-between gap-2 print:hidden">
            <h2 className="font-heading text-lg font-bold">{t("verifySummary")}</h2>
            <button
              type="button"
              onClick={() => setVerifyOpen(false)}
              className="min-h-12 rounded-lg border border-border px-3 text-sm font-semibold"
            >
              {t("close")}
            </button>
          </div>
          <VerificationSummaryPanel
            slug={slug}
            eventTitle={pickField(locale, festival, "title")}
            onJumpTab={(next) => {
              setVerifyOpen(false);
              switchTab(next);
            }}
          />
        </section>
      )}

      {/* TAB 3: BRACKETS & RESULTS */}
      {tab === "brackets" && (
        <div className={cn("space-y-5", verifyOpen && "print:hidden")}>
          {modules.length === 0 ? (
            <p className="rounded-xl border border-dashed border-border bg-card p-6 text-center text-base text-muted-foreground">
              {t("addGamesFirst")}
            </p>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap gap-2">
                  {modules.map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => setSelectedModId(m.id)}
                      className={cn(
                        "min-h-12 rounded-full px-4 text-sm font-bold",
                        m.id === activeModule?.id
                          ? "bg-primary text-primary-foreground"
                          : "border border-border bg-card hover:border-primary",
                      )}
                    >
                      {pickField(locale, m, "name")}
                    </button>
                  ))}
                </div>
                <button
                  type="button"
                  disabled={exportBusy !== null}
                  onClick={() => void handleExportAllBrackets()}
                  className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-card px-4 text-sm font-semibold hover:border-primary disabled:opacity-60"
                >
                  <FileSpreadsheet className="h-4 w-4 shrink-0" aria-hidden="true" />
                  {tExcel("exportAll")}
                </button>
              </div>

              {categories.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {categories.map((c) => (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => setSelectedCatId(c.id)}
                      className={cn(
                        "min-h-12 rounded-full px-4 text-sm font-semibold",
                        c.id === activeCategory?.id
                          ? "bg-foreground text-background"
                          : "border border-border bg-card hover:border-primary",
                      )}
                    >
                      {pickField(locale, c, "name")}
                    </button>
                  ))}
                </div>
              )}

              {activeModule && activeCategory && (
                <section className="space-y-4 rounded-2xl border border-border bg-card p-4 sm:p-5">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h2 className="font-heading text-lg font-bold">
                          {pickField(locale, activeModule, "name")} · {pickField(locale, activeCategory, "name")}
                        </h2>
                        <span
                          className={cn(
                            "rounded-full px-2.5 py-0.5 text-sm font-bold",
                            activeModule.live_status === "LIVE"
                              ? "bg-emerald-600 text-white"
                              : activeModule.live_status === "COMPLETED"
                                ? "bg-stone-200 text-stone-800 dark:bg-stone-800 dark:text-stone-200"
                                : "bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200",
                          )}
                        >
                          {tLive(`status.${activeModule.live_status ?? "UPCOMING"}`)}
                        </span>
                      </div>
                      <p className="text-sm text-muted-foreground">
                        {activeCategory.format === "DIRECT_PODIUM"
                          ? tDirectPodium("formats.DIRECT_PODIUM")
                          : t("matchCount", { count: matches.length })}
                      </p>
                      {!isStageTemplate(activeModule.template_type) && (
                        <label className="mt-2 inline-flex flex-wrap items-center gap-2 text-base font-medium text-foreground">
                          <span>{tDirectPodium("formatLabel")}</span>
                          <select
                            aria-label={tDirectPodium("formatLabel")}
                            value={activeCategory.format}
                            disabled={busy}
                            onChange={(e) => {
                              const nextFormat = e.target.value as CategoryFormatEnum;
                              void (async () => {
                                setBusy(true);
                                setError(null);
                                setNotice(null);
                                try {
                                  const res = await orOffline(
                                    updateCategory(activeCategory.id, {
                                      format: nextFormat,
                                    }),
                                  );
                                  if (!res.ok) {
                                    setError(
                                      replyError(res, tDirectPodium("formatUpdateError")),
                                    );
                                    return;
                                  }
                                  setNotice(tDirectPodium("formatUpdated"));
                                } catch {
                                  setError(tDirectPodium("formatUpdateError"));
                                  return;
                                } finally {
                                  setBusy(false);
                                }
                                await Promise.all([loadFestival(), loadCategory()]);
                              })();
                            }}
                            className="min-h-12 rounded-lg border border-input bg-background px-3 text-base font-semibold text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                          >
                            <option value="MANUAL">{tDirectPodium("formats.MANUAL")}</option>
                            <option value="KNOCKOUT">{tDirectPodium("formats.KNOCKOUT")}</option>
                            <option value="ROUND_ROBIN">{tDirectPodium("formats.ROUND_ROBIN")}</option>
                            <option value="GROUPS_KNOCKOUT">{tDirectPodium("formats.GROUPS_KNOCKOUT")}</option>
                            <option value="DIRECT_PODIUM">{tDirectPodium("formats.DIRECT_PODIUM")}</option>
                          </select>
                        </label>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {activeModule.live_status !== "LIVE" ? (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleToggleModuleLive(activeModule, "LIVE")}
                          className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-emerald-600 px-4 text-sm font-bold text-white hover:bg-emerald-700 disabled:opacity-60"
                        >
                          <Radio className="h-4 w-4" aria-hidden="true" />
                          {activeModule.live_status === "COMPLETED"
                            ? tLive("reopenLive")
                            : tLive("markLive")}
                        </button>
                      ) : (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleToggleModuleLive(activeModule, "COMPLETED")}
                          className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-stone-700 px-4 text-sm font-bold text-white hover:bg-stone-800 disabled:opacity-60"
                        >
                          <Check className="h-4 w-4" aria-hidden="true" />
                          {tLive("endLive")}
                        </button>
                      )}
                      {isStageTemplate(activeModule.template_type) ? (
                        <>
                          <Link
                            href={`/work/stage/${activeCategory.id}`}
                            className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-indigo-400 bg-indigo-50 px-4 text-base font-bold text-indigo-900 hover:bg-indigo-100 dark:border-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-200"
                          >
                            <ListChecks className="h-4 w-4 shrink-0" aria-hidden="true" />
                            {tQueue("openPanel")}
                          </Link>
                          <Link
                            href={`/work/judge/${activeCategory.id}`}
                            className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-indigo-600 px-4 text-sm font-bold text-white"
                          >
                            <Mic2 className="h-4 w-4" />
                            {t("openJudging")}
                          </Link>
                        </>
                      ) : activeCategory.format === "DIRECT_PODIUM" ? (
                        <>
                          <Link
                            href={`/work/podium/${activeCategory.id}`}
                            className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground"
                          >
                            <Trophy className="h-4 w-4 shrink-0" aria-hidden="true" />
                            {tDirectPodium("openScorer")}
                          </Link>
                          <Link
                            href={`/work/events/${slug}/paperwork?doc_type=heats&category_id=${activeCategory.id}`}
                            className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold hover:border-primary"
                          >
                            <Printer className="h-4 w-4 shrink-0" aria-hidden="true" />
                            {tDirectPodium("printHeatSheet")}
                          </Link>
                        </>
                      ) : (
                        <>
                          <Link
                            href={`/work/draw/${activeCategory.id}?event=${encodeURIComponent(slug)}`}
                            className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-bold text-primary-foreground"
                          >
                            <GitBranch className="h-4 w-4" />
                            {matches.length > 0 ? t("editDraw") : t("buildDraw")}
                          </Link>
                          <Link
                            href={`/work/podium/${activeCategory.id}`}
                            className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold hover:border-primary"
                          >
                            <Trophy className="h-4 w-4 shrink-0" aria-hidden="true" />
                            {tDirectPodium("openScorer")}
                          </Link>
                          <button
                            type="button"
                            onClick={() => setBracketExcelOpen(true)}
                            className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-sm font-semibold hover:border-primary"
                          >
                            <FileSpreadsheet className="h-4 w-4" aria-hidden="true" />
                            {tExcel("button")}
                          </button>
                          {matches.length > 0 && (
                            <Link
                              href={`/events/${slug}/bracket/${activeCategory.id}`}
                              className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-sm font-semibold hover:border-primary"
                            >
                              <Printer className="h-4 w-4" />
                              {t("sharePrintBracket")}
                            </Link>
                          )}
                        </>
                      )}
                    </div>
                  </div>

                  {!isStageTemplate(activeModule.template_type) &&
                    activeCategory.format !== "DIRECT_PODIUM" && (
                    matches.length === 0 ? (
                      <p className="rounded-xl border border-dashed border-border p-6 text-center text-base text-muted-foreground">
                        {t("noBracketYet")}
                      </p>
                    ) : (
                      <div className="space-y-2.5">
                        {matches.map((m) => {
                          const done = m.status === "COMPLETED" || m.status === "WALKOVER";
                          const summary = String(m.score_payload?.summary ?? "");
                          const isInnings = activeModule.template_type === "CRICKET_INNINGS";
                          return (
                            <div
                              key={m.id}
                              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-background p-4"
                            >
                              <div className="min-w-0">
                                <p className="text-sm font-semibold text-muted-foreground">
                                  {pickField(locale, m, "round_label")}
                                  {m.court_or_table ? ` · ${m.court_or_table}` : ""}
                                </p>
                                <p className="mt-1 text-base font-bold">
                                  <span className={m.winner_side === "A" ? "text-emerald-600" : ""}>
                                    {sideName(m.side_a_name, locale)}
                                  </span>{" "}
                                  <span className="font-normal text-muted-foreground">vs</span>{" "}
                                  <span className={m.winner_side === "B" ? "text-emerald-600" : ""}>
                                    {sideName(m.side_b_name, locale)}
                                  </span>
                                </p>
                                {summary && (
                                  <p className="mt-0.5 text-sm font-semibold text-muted-foreground">
                                    {summary}
                                  </p>
                                )}
                              </div>
                              <div className="flex flex-wrap items-center gap-2">
                                {isInnings ? (
                                  <>
                                    <Link
                                      href={`/work/lineup/${m.id}`}
                                      className="inline-flex min-h-12 items-center rounded-lg border border-border px-3 text-sm font-semibold hover:border-primary"
                                    >
                                      {t("lineup")}
                                    </Link>
                                    <Link
                                      href={`/work/scorecard/${m.id}`}
                                      className="inline-flex min-h-12 items-center rounded-lg bg-primary px-4 text-sm font-bold text-primary-foreground"
                                    >
                                      {t("openScoreboard")}
                                    </Link>
                                  </>
                                ) : (
                                  <button
                                    type="button"
                                    onClick={() => setQuickMatch(m)}
                                    className={cn(
                                      "inline-flex min-h-12 items-center gap-1.5 rounded-lg px-4 text-sm font-bold",
                                      done
                                        ? "border border-emerald-400 bg-emerald-50 text-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-200"
                                        : "bg-primary text-primary-foreground",
                                    )}
                                  >
                                    {done && <Check className="h-4 w-4" />}
                                    {done ? t("editResult") : t("enterResult")}
                                  </button>
                                )}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )
                  )}
                </section>
              )}
            </>
          )}
        </div>
      )}

      {/* TAB: SCHEDULE & LIVE (Spec 024 T034 + T040) */}
      {tab === "schedule" && (
        <div className={verifyOpen ? "print:hidden" : undefined}>
          <ScheduleLiveTab
            festivalId={festival.id}
            slug={slug}
            festivalStartDate={festival.start_date ?? null}
            modules={modules}
            onFestivalChanged={loadFestival}
          />
        </div>
      )}

      {/* TAB 5: WINNERS */}
      {tab === "winners" && (
        <div className={cn("space-y-5", verifyOpen && "print:hidden")}>
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-border bg-card p-4">
            <div>
              <h2 className="font-heading text-lg font-bold">{t("winnersTitle")}</h2>
              <p className="text-sm text-muted-foreground">{t("winnersHint")}</p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Link
                href={`/work/events/${slug}/awards`}
                className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-background px-4 text-sm font-semibold hover:border-primary"
              >
                <Award className="h-4 w-4" />
                {t("awardsLink")}
              </Link>
              <Link
                href={`/events/${slug}/winners`}
                className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-background px-4 text-sm font-semibold hover:border-primary"
              >
                <ExternalLink className="h-4 w-4" />
                {t("viewWinnersPage")}
              </Link>
            </div>
          </div>

          {modules.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {modules.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setSelectedModId(m.id)}
                  className={cn(
                    "min-h-12 rounded-full px-4 text-sm font-bold",
                    m.id === activeModule?.id
                      ? "bg-primary text-primary-foreground"
                      : "border border-border bg-card hover:border-primary",
                  )}
                >
                  {pickField(locale, m, "name")}
                </button>
              ))}
            </div>
          )}

          {categories.length === 0 ? (
            <p className="rounded-xl border border-dashed border-border bg-card p-6 text-center text-base text-muted-foreground">
              {t("noListsForWinners")}
            </p>
          ) : (
            <div className="space-y-4">
              {categories.map((c) => (
                <div key={c.id} className="space-y-2">
                  {c.format === "DIRECT_PODIUM" && (
                    <div className="flex flex-wrap justify-end gap-2">
                      <Link
                        href={`/work/podium/${c.id}`}
                        className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-primary bg-primary/10 px-4 text-base font-semibold text-primary hover:bg-primary/15"
                      >
                        <Trophy className="h-4 w-4 shrink-0" aria-hidden="true" />
                        {tDirectPodium("openScorer")}
                      </Link>
                    </div>
                  )}
                  <QuickPodiumPanel
                    categoryId={c.id}
                    listName={`${pickField(locale, activeModule, "name")} · ${pickField(locale, c, "name")}`}
                    onChanged={loadFestival}
                  />
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Confirm remove game modal */}
      {confirmRemoveGame && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md space-y-4 rounded-xl bg-card p-5 shadow-xl">
            <p className="text-base font-semibold">
              {t("confirmRemoveGame", { name: pickField(locale, confirmRemoveGame, "name") })}
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => void handleRemoveGame(confirmRemoveGame)}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-destructive px-4 font-bold text-white"
              >
                {t("removeGameShort")}
              </button>
              <button
                type="button"
                onClick={() => setConfirmRemoveGame(null)}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg border border-border px-4 font-semibold"
              >
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}

      {activeCategory && activeModule && !isStageTemplate(activeModule.template_type) && (
        <BracketExcelDialog
          open={bracketExcelOpen}
          onOpenChange={setBracketExcelOpen}
          categoryId={activeCategory.id}
          categoryName={`${pickField(locale, activeModule, "name")} · ${pickField(locale, activeCategory, "name")}`}
          isLocked={Boolean(
            drawLocked ||
              matches.some(
                (m) =>
                  m.status === "IN_PROGRESS" ||
                  m.status === "COMPLETED" ||
                  m.status === "WALKOVER",
              ),
          )}
          onImported={async () => {
            await Promise.all([loadCategory(), loadFestival()]);
          }}
        />
      )}

      <QuickResultSheet
        match={quickMatch}
        allowDraw={
          activeCategory?.format === "ROUND_ROBIN" ||
          activeCategory?.format === "MANUAL" ||
          quickMatch?.stage === "GROUP"
        }
        canClear={quickMatch ? canClearMatch(quickMatch) : true}
        onOpenChange={(open) => !open && setQuickMatch(null)}
        onSaved={loadCategory}
      />
    </div>
  );
}

type ModuleFeeDraft = {
  amount: string;
  override: "" | FeeBillingBasisEnum;
};

/**
 * Spec 028 (US1 / T011): Festival fee billing basis, bilingual payment instructions,
 * confirmation flow for 409 billing_basis_change_confirmation_required, and per-activity
 * entry_fee_amount / fee_billing_basis_override controls.
 */
function FestivalFeeSettingsSection({
  festival,
  slug,
  locale,
  onSaved,
}: {
  festival: FestivalDetail;
  slug: string;
  locale: string;
  onSaved: () => Promise<void>;
}) {
  const tFees = useTranslations("eventManager.fees");

  const [billingBasis, setBillingBasis] = useState<FeeBillingBasisEnum>(
    festival.fee_billing_basis ?? "PER_ACTIVITY",
  );
  const [instructionsEn, setInstructionsEn] = useState(
    festival.fee_instructions ?? "",
  );
  const [instructionsHi, setInstructionsHi] = useState(
    festival.fee_instructions_hi ?? "",
  );
  const [organizerEn, setOrganizerEn] = useState(festival.organizer_name ?? "");
  const [organizerHi, setOrganizerHi] = useState(festival.organizer_name_hi ?? "");
  const [paymentMode, setPaymentMode] = useState<PaymentModeEnum>(
    festival.payment_mode ?? "CASH_AT_VENUE",
  );
  const [savingFestival, setSavingFestival] = useState(false);
  const [festivalError, setFestivalError] = useState<string | null>(null);
  const [festivalNotice, setFestivalNotice] = useState<string | null>(null);
  const [confirmFestival, setConfirmFestival] = useState(false);
  // The activity whose own billing rule is waiting for a yes (null: none).
  const [confirmModule, setConfirmModule] = useState<ActivityModule | null>(null);
  const confirmOpen = confirmFestival || confirmModule !== null;
  const closeConfirm = () => {
    setConfirmFestival(false);
    setConfirmModule(null);
  };
  const confirmDialogRef = useRef<HTMLDivElement | null>(null);
  const saveButtonRef = useRef<HTMLButtonElement | null>(null);

  const [moduleDrafts, setModuleDrafts] = useState<Record<string, ModuleFeeDraft>>(
    () => {
      const next: Record<string, ModuleFeeDraft> = {};
      for (const mod of festival.modules ?? []) {
        next[mod.id] = {
          amount: String(mod.entry_fee_amount ?? 0),
          override: (mod.fee_billing_basis_override ?? "") as "" | FeeBillingBasisEnum,
        };
      }
      return next;
    },
  );
  const [savingModuleId, setSavingModuleId] = useState<string | null>(null);
  const [moduleErrors, setModuleErrors] = useState<Record<string, string>>({});
  const [moduleNotices, setModuleNotices] = useState<Record<string, string>>({});

  useEffect(() => {
    setBillingBasis(festival.fee_billing_basis ?? "PER_ACTIVITY");
    setInstructionsEn(festival.fee_instructions ?? "");
    setInstructionsHi(festival.fee_instructions_hi ?? "");
    setOrganizerEn(festival.organizer_name ?? "");
    setOrganizerHi(festival.organizer_name_hi ?? "");
    setPaymentMode(festival.payment_mode ?? "CASH_AT_VENUE");
  }, [
    festival.id,
    festival.fee_billing_basis,
    festival.fee_instructions,
    festival.fee_instructions_hi,
    festival.organizer_name,
    festival.organizer_name_hi,
    festival.payment_mode,
  ]);

  useEffect(() => {
    const next: Record<string, ModuleFeeDraft> = {};
    for (const mod of festival.modules ?? []) {
      next[mod.id] = {
        amount: String(mod.entry_fee_amount ?? 0),
        override: (mod.fee_billing_basis_override ?? "") as "" | FeeBillingBasisEnum,
      };
    }
    setModuleDrafts(next);
  }, [festival.modules]);

  useEffect(() => {
    if (!confirmOpen) return;
    const prevFocused =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : saveButtonRef.current;
    const raf = window.requestAnimationFrame(() => {
      const target = confirmDialogRef.current;
      if (!target) return;
      const focusables = target.querySelectorAll<HTMLElement>(
        'button:not([disabled]), [tabindex]:not([tabindex="-1"])',
      );
      if (focusables.length > 0) focusables[0].focus();
      else target.focus();
    });
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setConfirmFestival(false);
        setConfirmModule(null);
        return;
      }
      if (e.key !== "Tab") return;
      const target = confirmDialogRef.current;
      if (!target) return;
      const focusables = Array.from(
        target.querySelectorAll<HTMLElement>(
          'button:not([disabled]), [tabindex]:not([tabindex="-1"])',
        ),
      );
      if (focusables.length === 0) {
        e.preventDefault();
        return;
      }
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey && (document.activeElement === first || !target.contains(document.activeElement))) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && (document.activeElement === last || !target.contains(document.activeElement))) {
        e.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.cancelAnimationFrame(raf);
      window.removeEventListener("keydown", onKeyDown);
      if (prevFocused && prevFocused.isConnected) prevFocused.focus();
    };
  }, [confirmOpen]);

  const handleSaveFestivalFees = async (confirmBasisChange = false) => {
    if (!slug || savingFestival) return;
    setSavingFestival(true);
    setFestivalError(null);
    setFestivalNotice(null);

    try {
      const body: Record<string, unknown> = {
        fee_billing_basis: billingBasis,
        fee_instructions: instructionsEn,
        fee_instructions_hi: instructionsHi,
        organizer_name: organizerEn.trim(),
        organizer_name_hi: organizerHi.trim(),
        payment_mode: paymentMode,
      };
      if (confirmBasisChange) {
        body.confirm_billing_basis_change = true;
      }
      const res = await apiFetch<FestivalDetail>(
        `/api/v1/festivals/${encodeURIComponent(slug)}/`,
        {
          method: "PATCH",
          body: JSON.stringify(body),
        },
      );
      if (!res.ok) {
        const errCode = String(res.errorBody?.code ?? "");
        if (
          res.status === 409 &&
          errCode === "billing_basis_change_confirmation_required"
        ) {
          setConfirmFestival(true);
          return;
        }
        setFestivalError(tFees("festivalFeesSaveError"));
        return;
      }
      setConfirmFestival(false);
      setFestivalNotice(tFees("feeSettingsSaved"));
      await onSaved();
    } catch {
      setFestivalError(tFees("festivalFeesSaveError"));
    } finally {
      setSavingFestival(false);
    }
  };

  const handleSaveModuleFee = async (mod: ActivityModule, confirmBasisChange = false) => {
    if (savingModuleId) return;
    const draft = moduleDrafts[mod.id] ?? {
      amount: String(mod.entry_fee_amount ?? 0),
      override: (mod.fee_billing_basis_override ?? "") as "" | FeeBillingBasisEnum,
    };
    const rawAmount = draft.amount.trim();
    if (!/^\d+$/.test(rawAmount)) {
      setModuleErrors((prev) => ({ ...prev, [mod.id]: tFees("activityFeeInvalid") }));
      setModuleNotices((prev) => ({ ...prev, [mod.id]: "" }));
      return;
    }

    setSavingModuleId(mod.id);
    setModuleErrors((prev) => ({ ...prev, [mod.id]: "" }));
    setModuleNotices((prev) => ({ ...prev, [mod.id]: "" }));

    try {
      const res = await apiFetch<ActivityModule>(
        `/api/v1/modules/${encodeURIComponent(mod.id)}/`,
        {
          method: "PATCH",
          body: JSON.stringify({
            entry_fee_amount: Number(rawAmount),
            fee_billing_basis_override: draft.override,
            ...(confirmBasisChange ? { confirm_billing_basis_change: true } : {}),
          }),
        },
      );
      if (
        res.status === 409 &&
        String(res.errorBody?.code ?? "") === "billing_basis_change_confirmation_required"
      ) {
        setConfirmModule(mod);
        return;
      }
      setConfirmModule(null);
      if (!res.ok) {
        setModuleErrors((prev) => ({
          ...prev,
          [mod.id]: tFees("activityFeeSaveError"),
        }));
        return;
      }
      setModuleNotices((prev) => ({
        ...prev,
        [mod.id]: tFees("activityFeeSaved"),
      }));
      await onSaved();
    } catch {
      setModuleErrors((prev) => ({
        ...prev,
        [mod.id]: tFees("activityFeeSaveError"),
      }));
    } finally {
      setSavingModuleId(null);
    }
  };

  const modules = festival.modules ?? [];

  return (
    <section className="space-y-5 rounded-xl border border-border p-4 sm:p-5">
      <div className="space-y-1">
        <h3 className="font-heading text-lg font-bold text-foreground">
          {tFees("heading")}
        </h3>
        <p className="text-base text-muted-foreground">{tFees("description")}</p>
      </div>

      {/* Spec 032: whose event it is, for every paper, and how the fee is paid */}
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block space-y-1.5">
          <span className="text-base font-semibold">{tFees("organizerHiLabel")}</span>
          <input
            type="text"
            lang="hi"
            maxLength={200}
            value={organizerHi}
            onChange={(e) => setOrganizerHi(e.target.value)}
            className="min-h-12 w-full rounded-xl border border-border bg-background px-3 text-base"
          />
        </label>
        <label className="block space-y-1.5">
          <span className="text-base font-semibold">{tFees("organizerEnLabel")}</span>
          <input
            type="text"
            maxLength={200}
            value={organizerEn}
            onChange={(e) => setOrganizerEn(e.target.value)}
            className="min-h-12 w-full rounded-xl border border-border bg-background px-3 text-base"
          />
        </label>
        <p className="text-base text-muted-foreground sm:col-span-2">{tFees("organizerHint")}</p>
      </div>
      <fieldset className="space-y-2.5">
        <legend className="text-base font-semibold">{tFees("paymentModeLabel")}</legend>
        <div className="grid gap-3 sm:grid-cols-2">
          {(["CASH_AT_VENUE", "CASH_OR_PHOTO", "PAYMENT_PHOTO"] as const).map((mode) => (
            <label
              key={mode}
              className={cn(
                "flex min-h-12 cursor-pointer items-start gap-3 rounded-xl border p-3.5",
                paymentMode === mode ? "border-primary bg-primary/5" : "border-border bg-background",
              )}
            >
              <input
                type="radio"
                name={`payment-mode-${festival.id}`}
                checked={paymentMode === mode}
                onChange={() => setPaymentMode(mode)}
                className="mt-1 h-5 w-5 shrink-0"
              />
              <span className="min-w-0 space-y-0.5 text-base">
                <span className="block font-semibold">{tFees(`paymentMode.${mode}`)}</span>
                <span className="block text-muted-foreground">
                  {tFees(`paymentModeHint.${mode}`)}
                </span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>

      {/* Festival billing basis */}
      <fieldset className="space-y-2.5">
        <legend className="text-base font-semibold text-foreground">
          {tFees("billingBasisLabel")}
        </legend>
        <div className="grid gap-3 sm:grid-cols-2">
          {(
            [
              {
                value: "PER_ACTIVITY" as FeeBillingBasisEnum,
                label: tFees("billingBasisPerActivity"),
                hint: tFees("billingBasisPerActivityHint"),
              },
              {
                value: "PER_ENTRY" as FeeBillingBasisEnum,
                label: tFees("billingBasisPerEntry"),
                hint: tFees("billingBasisPerEntryHint"),
              },
              {
                value: "PER_TEAM" as FeeBillingBasisEnum,
                label: tFees("billingBasisPerTeam"),
                hint: tFees("billingBasisPerTeamHint"),
              },
            ] as const
          ).map((option) => (
            <label
              key={option.value}
              className={cn(
                "flex min-h-12 cursor-pointer items-start gap-3 rounded-xl border p-3.5 transition-colors",
                billingBasis === option.value
                  ? "border-primary bg-primary/5"
                  : "border-border bg-background hover:border-primary/60",
              )}
            >
              <input
                type="radio"
                name={`fee-basis-${festival.id}`}
                value={option.value}
                checked={billingBasis === option.value}
                onChange={() => setBillingBasis(option.value)}
                className="mt-1 h-5 w-5 shrink-0"
              />
              <span className="min-w-0 space-y-0.5">
                <span className="block text-base font-semibold text-foreground">
                  {option.label}
                </span>
                <span className="block text-base text-muted-foreground">
                  {option.hint}
                </span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>

      {/* Bilingual fee instructions */}
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block space-y-1.5">
          <span className="text-base font-semibold text-foreground">
            {tFees("feeInstructionsEnLabel")}
          </span>
          <textarea
            rows={3}
            value={instructionsEn}
            onChange={(e) => setInstructionsEn(e.target.value)}
            placeholder={tFees("feeInstructionsEnPlaceholder")}
            className="min-h-24 w-full rounded-xl border border-border bg-background px-3 py-2.5 text-base text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
        </label>
        <label className="block space-y-1.5">
          <span className="text-base font-semibold text-foreground">
            {tFees("feeInstructionsHiLabel")}
          </span>
          <textarea
            rows={3}
            value={instructionsHi}
            onChange={(e) => setInstructionsHi(e.target.value)}
            placeholder={tFees("feeInstructionsHiPlaceholder")}
            className="min-h-24 w-full rounded-xl border border-border bg-background px-3 py-2.5 text-base text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
        </label>
      </div>

      {festivalError ? (
        <p
          role="alert"
          className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-base font-medium text-destructive"
        >
          {festivalError}
        </p>
      ) : null}

      {festivalNotice ? (
        <p
          role="status"
          className="rounded-lg bg-emerald-100 px-3 py-2 text-base font-medium text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
        >
          {festivalNotice}
        </p>
      ) : null}

      <button
        ref={saveButtonRef}
        type="button"
        disabled={savingFestival}
        onClick={() => void handleSaveFestivalFees(false)}
        className="min-h-12 w-full rounded-xl bg-primary px-5 text-base font-bold text-primary-foreground disabled:opacity-60 sm:w-auto"
      >
        {savingFestival ? tFees("savingFeeSettings") : tFees("saveFeeSettings")}
      </button>

      {/* Per-activity fee settings */}
      <div className="space-y-3 border-t border-border pt-4">
        <div className="space-y-0.5">
          <h4 className="font-heading text-base font-bold text-foreground">
            {tFees("activityFeesTitle")}
          </h4>
          <p className="text-base text-muted-foreground">
            {tFees("activityFeesHint")}
          </p>
        </div>

        {modules.length === 0 ? (
          <p className="rounded-xl border border-dashed border-border p-4 text-center text-base text-muted-foreground">
            {tFees("noActivitiesYet")}
          </p>
        ) : (
          <ul className="space-y-3">
            {modules.map((mod) => {
              const draft = moduleDrafts[mod.id] ?? {
                amount: String(mod.entry_fee_amount ?? 0),
                override: (mod.fee_billing_basis_override ?? "") as
                  | ""
                  | FeeBillingBasisEnum,
              };
              const isSaving = savingModuleId === mod.id;
              const modErr = moduleErrors[mod.id];
              const modNotice = moduleNotices[mod.id];
              const savedFee = Number(mod.entry_fee_amount ?? 0);

              return (
                <li
                  key={mod.id}
                  className="space-y-3 rounded-xl border border-border bg-background p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-base font-semibold text-foreground">
                      {pickField(locale, mod, "name")}
                    </span>
                    {savedFee === 0 ? (
                      <span className="inline-flex items-center rounded-full border border-border bg-secondary px-3 py-1 text-base font-medium text-secondary-foreground">
                        {tFees("freeLabel")}
                      </span>
                    ) : null}
                  </div>

                  <div className="grid gap-3 sm:grid-cols-[160px_1fr_auto] sm:items-end">
                    <label className="block space-y-1">
                      <span className="text-base font-medium text-foreground">
                        {tFees("activityFeeLabel")}
                      </span>
                      <input
                        type="number"
                        inputMode="numeric"
                        min={0}
                        step={1}
                        value={draft.amount}
                        onChange={(e) =>
                          setModuleDrafts((prev) => ({
                            ...prev,
                            [mod.id]: { ...draft, amount: e.target.value },
                          }))
                        }
                        className="min-h-12 w-full rounded-xl border border-border bg-card px-3 text-base text-foreground tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      />
                    </label>

                    <label className="block space-y-1">
                      <span className="text-base font-medium text-foreground">
                        {tFees("billingBasisOverrideLabel")}
                      </span>
                      <select
                        value={draft.override}
                        onChange={(e) =>
                          setModuleDrafts((prev) => ({
                            ...prev,
                            [mod.id]: {
                              ...draft,
                              override: e.target.value as "" | FeeBillingBasisEnum,
                            },
                          }))
                        }
                        className="min-h-12 w-full rounded-xl border border-border bg-card px-3 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        <option value="">{tFees("billingBasisOverrideInherit")}</option>
                        <option value="PER_ACTIVITY">
                          {tFees("billingBasisPerActivity")}
                        </option>
                        <option value="PER_ENTRY">
                          {tFees("billingBasisPerEntry")}
                        </option>
                        <option value="PER_TEAM">
                          {tFees("billingBasisPerTeam")}
                        </option>
                      </select>
                    </label>

                    <button
                      type="button"
                      disabled={isSaving || savingModuleId !== null}
                      onClick={() => void handleSaveModuleFee(mod)}
                      className="min-h-12 rounded-xl border border-border bg-secondary px-5 text-base font-semibold text-foreground hover:border-primary disabled:opacity-60"
                    >
                      {isSaving ? tFees("savingActivityFee") : tFees("saveActivityFee")}
                    </button>
                  </div>

                  {modErr ? (
                    <p
                      role="alert"
                      className="text-base font-medium text-destructive"
                    >
                      {modErr}
                    </p>
                  ) : null}
                  {modNotice ? (
                    <p
                      role="status"
                      className="text-base font-medium text-emerald-700 dark:text-emerald-300"
                    >
                      {modNotice}
                    </p>
                  ) : null}

                  <ActivityPreEventSettingsEditor
                    mod={mod}
                    onSaved={onSaved}
                  />
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Confirmation dialog for 409 billing_basis_change_confirmation_required */}
      {confirmOpen ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby={`billing-basis-confirm-title-${festival.id}`}
          onClick={() => !savingFestival && !savingModuleId && closeConfirm()}
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center"
        >
          <div
            ref={confirmDialogRef}
            tabIndex={-1}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md space-y-4 rounded-2xl bg-card p-5 shadow-xl focus:outline-none"
          >
            <h4
              id={`billing-basis-confirm-title-${festival.id}`}
              className="font-heading text-lg font-bold text-foreground"
            >
              {tFees("billingBasisConfirmTitle")}
            </h4>
            {confirmModule ? (
              <p className="text-base font-semibold text-foreground">
                {pickField(locale, confirmModule, "name")}
              </p>
            ) : null}
            <p className="text-base text-muted-foreground">
              {tFees("billingBasisConfirmBody")}
            </p>
            <div className="flex flex-col gap-2 sm:flex-row">
              <button
                type="button"
                disabled={savingFestival || savingModuleId !== null}
                onClick={() =>
                  void (confirmModule
                    ? handleSaveModuleFee(confirmModule, true)
                    : handleSaveFestivalFees(true))
                }
                className="min-h-12 flex-1 rounded-xl bg-primary px-4 text-base font-bold text-primary-foreground disabled:opacity-60"
              >
                {savingFestival || savingModuleId !== null
                  ? tFees("savingFeeSettings")
                  : tFees("billingBasisConfirmAction")}
              </button>
              <button
                type="button"
                disabled={savingFestival || savingModuleId !== null}
                onClick={closeConfirm}
                className="min-h-12 flex-1 rounded-xl border border-border px-4 text-base font-semibold text-foreground disabled:opacity-60"
              >
                {tFees("billingBasisConfirmCancel")}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}

const PROMPT_KEY_RX = /^[a-z0-9][a-z0-9_-]{0,39}$/;

function parsePromptsFromModule(raw: unknown): IntakePromptOption[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === "object")
    .map((item) => ({
      key: String(item.key ?? ""),
      label: String(item.label ?? ""),
      label_hi: String(item.label_hi ?? ""),
      kind: item.kind === "choice" ? "choice" : "text",
      choices: Array.isArray(item.choices)
        ? item.choices
            .filter((c): c is Record<string, unknown> => Boolean(c) && typeof c === "object")
            .map((c) => ({
              value: String(c.value ?? ""),
              label: String(c.label ?? ""),
              label_hi: String(c.label_hi ?? ""),
            }))
        : [],
      required: Boolean(item.required),
      is_public: Boolean(item.is_public),
    }));
}

/**
 * Spec 028 (US3 / T021): Collapsible per-activity deadline, cap-exemption toggle,
 * bilingual custom intake prompts builder (is_public default off), and rules declaration.
 */
function ActivityPreEventSettingsEditor({
  mod,
  onSaved,
}: {
  mod: ActivityModule;
  onSaved: () => Promise<void>;
}) {
  const tAct = useTranslations("eventManager.activitySettings");

  const [closesAt, setClosesAt] = useState(lastDay(mod.entries_close_at));
  const [countsTowardCap, setCountsTowardCap] = useState(mod.counts_toward_cap !== false);
  const [prompts, setPrompts] = useState<IntakePromptOption[]>(() =>
    parsePromptsFromModule(mod.intake_prompts),
  );
  const [rulesRequired, setRulesRequired] = useState(Boolean(mod.rules_declaration_required));
  const [rulesTextEn, setRulesTextEn] = useState(mod.rules_declaration_text ?? "");
  const [rulesTextHi, setRulesTextHi] = useState(mod.rules_declaration_text_hi ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    setClosesAt(lastDay(mod.entries_close_at));
    setCountsTowardCap(mod.counts_toward_cap !== false);
    setPrompts(parsePromptsFromModule(mod.intake_prompts));
    setRulesRequired(Boolean(mod.rules_declaration_required));
    setRulesTextEn(mod.rules_declaration_text ?? "");
    setRulesTextHi(mod.rules_declaration_text_hi ?? "");
  }, [
    mod.id,
    mod.entries_close_at,
    mod.counts_toward_cap,
    mod.intake_prompts,
    mod.rules_declaration_required,
    mod.rules_declaration_text,
    mod.rules_declaration_text_hi,
  ]);

  const updatePrompt = (idx: number, patch: Partial<IntakePromptOption>) => {
    setPrompts((prev) => prev.map((p, i) => (i === idx ? { ...p, ...patch } : p)));
    setError(null);
    setNotice(null);
  };

  const addPrompt = () => {
    if (prompts.length >= 10) {
      setError(tAct("maxPromptsError"));
      return;
    }
    setPrompts((prev) => [
      ...prev,
      { key: "", label: "", label_hi: "", kind: "text", choices: [], required: false, is_public: false },
    ]);
    setError(null);
    setNotice(null);
  };

  const removePrompt = (idx: number) => {
    setPrompts((prev) => prev.filter((_, i) => i !== idx));
    setError(null);
  };

  const updateChoice = (
    pIdx: number,
    cIdx: number,
    patch: Partial<IntakePromptChoiceOption>,
  ) => {
    setPrompts((prev) =>
      prev.map((p, i) => {
        if (i !== pIdx) return p;
        const choices = (p.choices ?? []).map((c, j) => (j === cIdx ? { ...c, ...patch } : c));
        return { ...p, choices };
      }),
    );
    setError(null);
  };

  const addChoice = (pIdx: number) => {
    setPrompts((prev) =>
      prev.map((p, i) => {
        if (i !== pIdx) return p;
        const choices = [...(p.choices ?? []), { value: "", label: "", label_hi: "" }];
        return { ...p, choices };
      }),
    );
  };

  const removeChoice = (pIdx: number, cIdx: number) => {
    setPrompts((prev) =>
      prev.map((p, i) => {
        if (i !== pIdx) return p;
        return { ...p, choices: (p.choices ?? []).filter((_, j) => j !== cIdx) };
      }),
    );
  };

  const handleSave = async () => {
    if (saving) return;
    setError(null);
    setNotice(null);

    if (prompts.length > 10) {
      setError(tAct("maxPromptsError"));
      return;
    }

    const seenKeys = new Set<string>();
    const cleanedPrompts: IntakePromptOption[] = [];
    for (const p of prompts) {
      const key = p.key.trim().toLowerCase();
      const label = p.label.trim();
      const labelHi = p.label_hi.trim();
      if (!PROMPT_KEY_RX.test(key) || (!label && !labelHi)) {
        setError(tAct("invalidPromptError"));
        return;
      }
      if (seenKeys.has(key)) {
        setError(tAct("duplicatePromptKeyError"));
        return;
      }
      seenKeys.add(key);

      let choices: IntakePromptChoiceOption[] = [];
      if (p.kind === "choice") {
        choices = (p.choices ?? []).map((c) => ({
          value: c.value.trim(),
          label: c.label.trim(),
          label_hi: c.label_hi.trim(),
        }));
        if (
          choices.length === 0 ||
          choices.some((c) => !c.value || (!c.label && !c.label_hi))
        ) {
          setError(tAct("invalidPromptError"));
          return;
        }
        if (choices.length > 20) {
          setError(tAct("maxChoicesError"));
          return;
        }
        if (new Set(choices.map((c) => c.value)).size < choices.length) {
          setError(tAct("duplicateChoiceError"));
          return;
        }
      }

      cleanedPrompts.push({
        key,
        label,
        label_hi: labelHi,
        kind: p.kind,
        ...(p.kind === "choice" ? { choices } : {}),
        required: Boolean(p.required),
        is_public: Boolean(p.is_public),
      });
    }

    setSaving(true);
    try {
      const res = await apiFetch<ActivityModule>(
        `/api/v1/modules/${encodeURIComponent(mod.id)}/`,
        {
          method: "PATCH",
          body: JSON.stringify({
            entries_close_at: closesAt || null,
            counts_toward_cap: countsTowardCap,
            intake_prompts: cleanedPrompts,
            rules_declaration_required: rulesRequired,
            rules_declaration_text: rulesTextEn.trim(),
            rules_declaration_text_hi: rulesTextHi.trim(),
          }),
        },
      );
      if (!res.ok) {
        setError(tAct("activitySettingsError"));
        return;
      }
      setNotice(tAct("activitySettingsSaved"));
      await onSaved();
    } catch {
      setError(tAct("activitySettingsError"));
    } finally {
      setSaving(false);
    }
  };

  return (
    <details className="group rounded-xl border border-border bg-muted/20">
      <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between gap-2 px-3.5 py-2 text-base font-semibold text-foreground [&::-webkit-details-marker]:hidden">
        <span className="flex flex-wrap items-center gap-2">
          <span>{tAct("heading")}</span>
          {mod.counts_toward_cap === false ? (
            <span className="rounded-full bg-secondary px-2.5 py-0.5 text-base font-medium text-secondary-foreground">
              {tAct("capExemptBadge")}
            </span>
          ) : null}
        </span>
        <ChevronDown
          className="h-5 w-5 shrink-0 text-muted-foreground transition-transform group-open:rotate-180"
          aria-hidden="true"
        />
      </summary>
      <div className="space-y-4 border-t border-border p-3.5">
        <p className="text-base text-muted-foreground">{tAct("description")}</p>

        {/* Per-activity deadline & cap toggle */}
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block space-y-1">
            <span className="text-base font-semibold text-foreground">
              {tAct("entriesCloseAtLabel")}
            </span>
            <input
              type="date"
              value={closesAt}
              onChange={(e) => setClosesAt(e.target.value)}
              className="min-h-12 w-full rounded-xl border border-border bg-background px-3 text-base text-foreground"
            />
            <span className="block text-base text-muted-foreground">
              {tAct("entriesCloseAtHint")}
            </span>
          </label>

          <label className="flex min-h-12 cursor-pointer items-start gap-3 rounded-xl border border-border bg-background p-3">
            <input
              type="checkbox"
              checked={countsTowardCap}
              onChange={(e) => setCountsTowardCap(e.target.checked)}
              className="mt-1 h-5 w-5 shrink-0"
            />
            <span className="space-y-0.5">
              <span className="block text-base font-semibold text-foreground">
                {tAct("countsTowardCapLabel")}
              </span>
              <span className="block text-base text-muted-foreground">
                {tAct("countsTowardCapHint")}
              </span>
            </span>
          </label>
        </div>

        {/* Custom intake prompts builder */}
        <div className="space-y-3 border-t border-border pt-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0 space-y-0.5">
              <p className="text-base font-semibold text-foreground">
                {tAct("promptsHeading")}
              </p>
              <p className="text-base text-muted-foreground">{tAct("promptsHint")}</p>
            </div>
            <button
              type="button"
              disabled={prompts.length >= 10}
              onClick={addPrompt}
              className="inline-flex min-h-12 items-center gap-1.5 rounded-xl border border-border bg-background px-4 text-base font-semibold hover:border-primary disabled:opacity-50"
            >
              <Plus className="h-4 w-4 shrink-0" aria-hidden="true" />
              {tAct("addPrompt")}
            </button>
          </div>

          {prompts.map((p, pIdx) => (
            <div
              key={pIdx}
              className="space-y-3 rounded-xl border border-border bg-background p-3.5"
            >
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block space-y-1">
                  <span className="text-base font-medium text-foreground">
                    {tAct("promptKeyLabel")}
                  </span>
                  <input
                    type="text"
                    value={p.key}
                    onChange={(e) => updatePrompt(pIdx, { key: e.target.value })}
                    placeholder={tAct("promptKeyPlaceholder")}
                    className="min-h-12 w-full rounded-xl border border-border bg-card px-3 text-base"
                  />
                </label>
                <label className="block space-y-1">
                  <span className="text-base font-medium text-foreground">
                    {tAct("promptKindLabel")}
                  </span>
                  <select
                    value={p.kind}
                    onChange={(e) =>
                      updatePrompt(pIdx, {
                        kind: e.target.value === "choice" ? "choice" : "text",
                      })
                    }
                    className="min-h-12 w-full rounded-xl border border-border bg-card px-3 text-base"
                  >
                    <option value="text">{tAct("promptKindText")}</option>
                    <option value="choice">{tAct("promptKindChoice")}</option>
                  </select>
                </label>
                <label className="block space-y-1">
                  <span className="text-base font-medium text-foreground">
                    {tAct("promptLabelEn")}
                  </span>
                  <input
                    type="text"
                    maxLength={160}
                    value={p.label}
                    onChange={(e) => updatePrompt(pIdx, { label: e.target.value })}
                    className="min-h-12 w-full rounded-xl border border-border bg-card px-3 text-base"
                  />
                </label>
                <label className="block space-y-1">
                  <span className="text-base font-medium text-foreground">
                    {tAct("promptLabelHi")}
                  </span>
                  <input
                    type="text"
                    maxLength={160}
                    value={p.label_hi}
                    onChange={(e) => updatePrompt(pIdx, { label_hi: e.target.value })}
                    className="min-h-12 w-full rounded-xl border border-border bg-card px-3 text-base"
                  />
                </label>
              </div>

              <div className="flex flex-wrap gap-4">
                <label className="flex min-h-12 cursor-pointer items-center gap-2 text-base font-medium text-foreground">
                  <input
                    type="checkbox"
                    checked={Boolean(p.required)}
                    onChange={(e) => updatePrompt(pIdx, { required: e.target.checked })}
                    className="h-5 w-5"
                  />
                  <span>{tAct("promptRequired")}</span>
                </label>
                <label className="flex min-h-12 cursor-pointer items-start gap-2 text-base font-medium text-foreground">
                  <input
                    type="checkbox"
                    checked={Boolean(p.is_public)}
                    onChange={(e) => updatePrompt(pIdx, { is_public: e.target.checked })}
                    className="mt-1 h-5 w-5"
                  />
                  <span>
                    <span className="block">{tAct("promptIsPublic")}</span>
                    <span className="block text-base font-normal text-muted-foreground">
                      {tAct("promptIsPublicHint")}
                    </span>
                  </span>
                </label>
              </div>

              {p.kind === "choice" ? (
                <div className="space-y-2 rounded-lg border border-border bg-muted/20 p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-base font-semibold text-foreground">
                      {tAct("promptChoicesLabel")}
                    </span>
                    <button
                      type="button"
                      onClick={() => addChoice(pIdx)}
                      className="min-h-12 rounded-lg border border-border bg-background px-3 text-base font-semibold hover:border-primary"
                    >
                      {tAct("addChoice")}
                    </button>
                  </div>
                  {(p.choices ?? []).map((c, cIdx) => (
                    <div key={cIdx} className="grid gap-2 sm:grid-cols-[1fr_1fr_1fr_auto]">
                      <input
                        type="text"
                        placeholder={tAct("promptChoiceValue")}
                        value={c.value}
                        maxLength={60}
                        onChange={(e) => updateChoice(pIdx, cIdx, { value: e.target.value })}
                        className="min-h-12 rounded-lg border border-border bg-background px-3 text-base"
                      />
                      <input
                        type="text"
                        placeholder={tAct("promptChoiceLabelEn")}
                        value={c.label}
                        maxLength={120}
                        onChange={(e) => updateChoice(pIdx, cIdx, { label: e.target.value })}
                        className="min-h-12 rounded-lg border border-border bg-background px-3 text-base"
                      />
                      <input
                        type="text"
                        placeholder={tAct("promptChoiceLabelHi")}
                        value={c.label_hi}
                        maxLength={120}
                        onChange={(e) => updateChoice(pIdx, cIdx, { label_hi: e.target.value })}
                        className="min-h-12 rounded-lg border border-border bg-background px-3 text-base"
                      />
                      <button
                        type="button"
                        aria-label={tAct("removeChoice")}
                        onClick={() => removeChoice(pIdx, cIdx)}
                        className="inline-flex min-h-12 items-center justify-center rounded-lg border border-border px-3 text-base text-muted-foreground hover:border-destructive hover:text-destructive"
                      >
                        <Trash2 className="h-4 w-4" aria-hidden="true" />
                      </button>
                    </div>
                  ))}
                </div>
              ) : null}

              <button
                type="button"
                onClick={() => removePrompt(pIdx)}
                className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border px-3 text-base font-semibold text-muted-foreground hover:border-destructive hover:text-destructive"
              >
                <Trash2 className="h-4 w-4" aria-hidden="true" />
                {tAct("removePrompt")}
              </button>
            </div>
          ))}
        </div>

        {/* Rules declaration controls */}
        <div className="space-y-3 border-t border-border pt-3">
          <p className="text-base font-semibold text-foreground">
            {tAct("rulesDeclarationHeading")}
          </p>
          <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-xl border border-border bg-background p-3 text-base font-medium text-foreground">
            <input
              type="checkbox"
              checked={rulesRequired}
              onChange={(e) => setRulesRequired(e.target.checked)}
              className="h-5 w-5 shrink-0"
            />
            <span>{tAct("rulesDeclarationRequired")}</span>
          </label>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block space-y-1">
              <span className="text-base font-medium text-foreground">
                {tAct("rulesDeclarationTextEn")}
              </span>
              <input
                type="text"
                maxLength={300}
                value={rulesTextEn}
                onChange={(e) => setRulesTextEn(e.target.value)}
                className="min-h-12 w-full rounded-xl border border-border bg-background px-3 text-base"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-base font-medium text-foreground">
                {tAct("rulesDeclarationTextHi")}
              </span>
              <input
                type="text"
                maxLength={300}
                value={rulesTextHi}
                onChange={(e) => setRulesTextHi(e.target.value)}
                className="min-h-12 w-full rounded-xl border border-border bg-background px-3 text-base"
              />
            </label>
          </div>
        </div>

        {error ? (
          <p
            role="alert"
            className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-base font-medium text-destructive"
          >
            {error}
          </p>
        ) : null}
        {notice ? (
          <p
            role="status"
            className="rounded-lg bg-emerald-100 px-3 py-2 text-base font-medium text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
          >
            {notice}
          </p>
        ) : null}

        <button
          type="button"
          disabled={saving}
          onClick={() => void handleSave()}
          className="min-h-12 w-full rounded-xl bg-primary px-5 text-base font-bold text-primary-foreground disabled:opacity-60 sm:w-auto"
        >
          {saving ? tAct("savingActivitySettings") : tAct("saveActivitySettings")}
        </button>
      </div>
    </details>
  );
}

const NOM_SLUG_RX = /^[a-z0-9][a-z0-9-]{0,59}$/;

function parseNominationCategories(raw: unknown): NominationCategoryOption[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === "object")
    .map((item) => ({
      slug: String(item.slug ?? ""),
      name: String(item.name ?? ""),
      name_hi: String(item.name_hi ?? ""),
    }));
}

/**
 * Spec 028 (US4 / T027): Festival Talent Felicitation Nominations settings.
 */
function FestivalNominationSettingsSection({
  festival,
  slug,
  onSaved,
}: {
  festival: FestivalDetail;
  slug: string;
  onSaved: () => Promise<void>;
}) {
  const t = useTranslations("nominationSettings");
  const tNom = useTranslations("talentNominations");

  const [open, setOpen] = useState(Boolean(festival.nominations_open));
  const [closeAt, setCloseAt] = useState(toLocalInput(festival.nominations_close_at));
  const [instrEn, setInstrEn] = useState(festival.nomination_instructions ?? "");
  const [instrHi, setInstrHi] = useState(festival.nomination_instructions_hi ?? "");
  const [categories, setCategories] = useState<NominationCategoryOption[]>(() =>
    parseNominationCategories(festival.nomination_categories),
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    setOpen(Boolean(festival.nominations_open));
    setCloseAt(toLocalInput(festival.nominations_close_at));
    setInstrEn(festival.nomination_instructions ?? "");
    setInstrHi(festival.nomination_instructions_hi ?? "");
    setCategories(parseNominationCategories(festival.nomination_categories));
  }, [
    festival.id,
    festival.nominations_open,
    festival.nominations_close_at,
    festival.nomination_instructions,
    festival.nomination_instructions_hi,
    festival.nomination_categories,
  ]);

  const handleSave = async () => {
    if (saving) return;
    setError(null);
    setNotice(null);

    const seen = new Set<string>();
    const cleaned: NominationCategoryOption[] = [];
    for (const c of categories) {
      const s = c.slug.trim().toLowerCase();
      const name = c.name.trim();
      const nameHi = c.name_hi.trim();
      if (!NOM_SLUG_RX.test(s) || seen.has(s) || (!name && !nameHi)) {
        setError(t("invalidCategoryError"));
        return;
      }
      seen.add(s);
      cleaned.push({ slug: s, name, name_hi: nameHi });
    }

    setSaving(true);
    try {
      const res = await apiFetch<FestivalDetail>(
        `/api/v1/festivals/${encodeURIComponent(slug)}/`,
        {
          method: "PATCH",
          body: JSON.stringify({
            nominations_open: open,
            nominations_close_at: closeAt ? new Date(closeAt).toISOString() : null,
            nomination_instructions: instrEn.trim(),
            nomination_instructions_hi: instrHi.trim(),
            nomination_categories: cleaned,
          }),
        },
      );
      if (!res.ok) {
        setError(t("saveError"));
        return;
      }
      setNotice(t("saved"));
      await onSaved();
    } catch {
      setError(t("saveError"));
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="space-y-4 rounded-xl border border-border p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h3 className="font-heading text-lg font-bold text-foreground">
            {t("heading")}
          </h3>
          <p className="text-base text-muted-foreground">{t("description")}</p>
        </div>
        {festival.nominations_open ? (
          <Link
            href={`/events/${slug}/nominations`}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-primary px-4 text-base font-semibold text-primary hover:bg-primary/5"
          >
            <ExternalLink className="h-4 w-4 shrink-0" aria-hidden="true" />
            {tNom("openLink")}
          </Link>
        ) : null}
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-xl border border-border bg-background p-3 text-base font-semibold text-foreground">
          <input
            type="checkbox"
            checked={open}
            onChange={(e) => setOpen(e.target.checked)}
            className="h-5 w-5 shrink-0"
          />
          <span>{t("openToggle")}</span>
        </label>

        <label className="block space-y-1">
          <span className="text-base font-semibold text-foreground">
            {t("closeAtLabel")}
          </span>
          <input
            type="datetime-local"
            value={closeAt}
            onChange={(e) => setCloseAt(e.target.value)}
            className="min-h-12 w-full rounded-xl border border-border bg-background px-3 text-base"
          />
        </label>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block space-y-1">
          <span className="text-base font-semibold text-foreground">
            {t("instructionsEnLabel")}
          </span>
          <textarea
            rows={2}
            value={instrEn}
            onChange={(e) => setInstrEn(e.target.value)}
            className="min-h-20 w-full rounded-xl border border-border bg-background px-3 py-2 text-base"
          />
        </label>
        <label className="block space-y-1">
          <span className="text-base font-semibold text-foreground">
            {t("instructionsHiLabel")}
          </span>
          <textarea
            rows={2}
            value={instrHi}
            onChange={(e) => setInstrHi(e.target.value)}
            className="min-h-20 w-full rounded-xl border border-border bg-background px-3 py-2 text-base"
          />
        </label>
      </div>

      <div className="space-y-3 border-t border-border pt-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <p className="text-base font-semibold text-foreground">
              {t("categoriesHeading")}
            </p>
            <p className="text-base text-muted-foreground">{t("categoriesHint")}</p>
          </div>
          <button
            type="button"
            disabled={categories.length >= 30}
            onClick={() =>
              setCategories((prev) => [...prev, { slug: "", name: "", name_hi: "" }])
            }
            className="inline-flex min-h-12 items-center gap-1.5 rounded-xl border border-border bg-background px-4 text-base font-semibold hover:border-primary disabled:opacity-50"
          >
            <Plus className="h-4 w-4 shrink-0" aria-hidden="true" />
            {t("addCategory")}
          </button>
        </div>

        {categories.map((cat, idx) => (
          <div
            key={idx}
            className="grid gap-2 rounded-xl border border-border bg-background p-3 sm:grid-cols-[1fr_1fr_1fr_auto]"
          >
            <input
              type="text"
              placeholder={t("categorySlugLabel")}
              value={cat.slug}
              onChange={(e) =>
                setCategories((prev) =>
                  prev.map((c, i) => (i === idx ? { ...c, slug: e.target.value } : c)),
                )
              }
              className="min-h-12 rounded-lg border border-border bg-card px-3 text-base"
            />
            <input
              type="text"
              placeholder={t("categoryNameEnLabel")}
              value={cat.name}
              onChange={(e) =>
                setCategories((prev) =>
                  prev.map((c, i) => (i === idx ? { ...c, name: e.target.value } : c)),
                )
              }
              className="min-h-12 rounded-lg border border-border bg-card px-3 text-base"
            />
            <input
              type="text"
              placeholder={t("categoryNameHiLabel")}
              value={cat.name_hi}
              onChange={(e) =>
                setCategories((prev) =>
                  prev.map((c, i) => (i === idx ? { ...c, name_hi: e.target.value } : c)),
                )
              }
              className="min-h-12 rounded-lg border border-border bg-card px-3 text-base"
            />
            <button
              type="button"
              aria-label={t("removeCategory")}
              onClick={() => setCategories((prev) => prev.filter((_, i) => i !== idx))}
              className="inline-flex min-h-12 items-center justify-center rounded-lg border border-border px-3 text-base text-muted-foreground hover:border-destructive hover:text-destructive"
            >
              <Trash2 className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        ))}
      </div>

      {error ? (
        <p role="alert" className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-base font-medium text-destructive">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p role="status" className="rounded-lg bg-emerald-100 px-3 py-2 text-base font-medium text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
          {notice}
        </p>
      ) : null}

      <button
        type="button"
        disabled={saving}
        onClick={() => void handleSave()}
        className="min-h-12 w-full rounded-xl bg-primary px-5 text-base font-bold text-primary-foreground disabled:opacity-60 sm:w-auto"
      >
        {saving ? t("saving") : t("saveButton")}
      </button>
    </section>
  );
}
