"use client";

import {
  apiFetch,
  type ActivityModule,
  type ActivityType,
  type AdminMemberProfile,
  type CategoryDetail,
  type EventCategory,
  type FestivalDetail,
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
import { QuickPodiumPanel } from "@/components/domain/events/quick-podium-panel";
import { QuickResultSheet } from "@/components/domain/events/quick-result-sheet";
import { RegistrationExcelPanel } from "@/components/domain/events/registration-excel-panel";
import { ScheduleLiveTab } from "@/components/domain/events/schedule-live-tab";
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
import { sideName } from "@/lib/draw";
import type { EntryPerson } from "@/lib/entries";
import {
  createFestivalModule,
  deleteModule,
  fetchCategoryDetail,
  fetchDraw,
  fetchFestivalDetail,
  fetchLibrary,
  updateFestival,
} from "@/lib/events/api";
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
  const tExcel = useTranslations("bracketExcel");
  const tRegExcel = useTranslations("registrationExcel");
  const tLive = useTranslations("live");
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
    const [claimsRes, receiptsRes] = await Promise.all([
      fetchFestivalIdentityClaims(slug, { status: "PENDING" }).catch(() => null),
      fetchFestivalPaymentReceipts(slug, { status: "PENDING" }).catch(() => null),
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

  const canOverrideCap = useMemo(() => {
    if (session.is_global_admin) return true;
    const scope = manageScope(session.profile?.roles);
    return scope.all || (festival ? scope.eventIds.includes(festival.id) : false);
  }, [session.is_global_admin, session.profile?.roles, festival]);

  const totalRequestsBadge =
    waitingCount + pendingEditsCount + pendingClaimsCount + pendingReceiptsCount;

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
      setError(res.error || t("saveError"));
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
      setError(res.error || t("removeGameError"));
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
        <div className={verifyOpen ? "print:hidden" : undefined}>
          <IntakeRequestsTab
            festivalId={festival.id}
            slug={slug}
            canOverrideCap={canOverrideCap}
            pendingEditsCount={pendingEditsCount}
            pendingClaimsCount={pendingClaimsCount}
            pendingReceiptsCount={pendingReceiptsCount}
            onChanged={(c) => setWaitingCount(c.waiting)}
            onEditCountsChange={handleEditCountsChange}
            onClaimCountsChange={handleClaimCountsChange}
            onReceiptCountsChange={handleReceiptCountsChange}
            onRefreshEditsCount={refreshPendingEditsCount}
            onRefreshExtraCounts={refreshPendingExtraCounts}
          />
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
                        {t("matchCount", { count: matches.length })}
                      </p>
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
                        <Link
                          href={`/work/judge/${activeCategory.id}`}
                          className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-indigo-600 px-4 text-sm font-bold text-white"
                        >
                          <Mic2 className="h-4 w-4" />
                          {t("openJudging")}
                        </Link>
                      ) : (
                        <>
                          <Link
                            href={`/work/draw/${activeCategory.id}?event=${encodeURIComponent(slug)}`}
                            className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-bold text-primary-foreground"
                          >
                            <GitBranch className="h-4 w-4" />
                            {matches.length > 0 ? t("editDraw") : t("buildDraw")}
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

                  {!isStageTemplate(activeModule.template_type) && (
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
                <QuickPodiumPanel
                  key={c.id}
                  categoryId={c.id}
                  listName={`${pickField(locale, activeModule, "name")} · ${pickField(locale, c, "name")}`}
                  onChanged={loadFestival}
                />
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
