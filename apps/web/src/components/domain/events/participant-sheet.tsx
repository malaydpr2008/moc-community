"use client";

import {
  ChevronDown,
  ChevronUp,
  LayoutGrid,
  Lock,
  Pencil,
  PencilLine,
  Printer,
  ReceiptText,
  Search,
  Table2,
  Unlock,
  UserCheck,
  UserPlus,
  Users,
  WifiOff,
  X,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { AdminDirectEditSheet } from "@/components/domain/events/admin-direct-edit-sheet";
import { IdentityClaimSheet } from "@/components/domain/events/identity-claim-sheet";
import { MySheetStatusStrip } from "@/components/domain/events/my-sheet-status-strip";
import { PaymentReceiptSheet } from "@/components/domain/events/payment-receipt-sheet";
import { SuggestEditSheet } from "@/components/domain/events/suggest-edit-sheet";
import { useReplyError } from "@/components/domain/events/use-reply-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { InfoTip } from "@/components/ui/info-tip";
import { Input } from "@/components/ui/input";
import { Link } from "@/i18n/routing";
import { answerValue } from "@/lib/events/intake";
import {
  fetchMySheetStatus,
  fetchParticipantSheet,
  type EntryPaymentDisplayStatusEnum,
  type MySheetStatusResponse,
  type ParticipantSheetCounts,
  type ParticipantSheetFilters,
  type ParticipantSheetResponse,
  type ParticipantSheetRow,
} from "@/lib/events/sheet-api";
import { localDb } from "@/lib/offline/db";
import { getMeta, setMeta } from "@/lib/offline/sync-client";
import { pick, pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 50;

type ViewMode = "cards" | "sheet";

function sheetCacheKey(
  festivalSlug: string,
  moduleSlug?: string,
  categoryId?: string,
): string {
  return `participant_sheet_public:${festivalSlug}:${moduleSlug || "*"}:${categoryId || "*"}`;
}

function toPublicOfflineSnapshot(
  response: ParticipantSheetResponse,
): ParticipantSheetResponse {
  // Strictly strip all staff-only / private / per-user / payment status fields
  // before persisting in IndexedDB (only public activity fee rules are kept).
  return {
    festival: {
      id: response.festival.id,
      slug: response.festival.slug,
      title: response.festival.title,
      title_hi: response.festival.title_hi,
      status: response.festival.status,
      start_date: response.festival.start_date ?? null,
      end_date: response.festival.end_date ?? null,
      venue: response.festival.venue ?? "",
      venue_hi: response.festival.venue_hi ?? "",
      entries_close_at: response.festival.entries_close_at ?? null,
      public_intake_open: response.festival.public_intake_open,
      fee_billing_basis: response.festival.fee_billing_basis,
      fee_instructions: response.festival.fee_instructions,
      fee_instructions_hi: response.festival.fee_instructions_hi,
      payment_mode: response.festival.payment_mode,
      nominations_open: Boolean(response.festival.nominations_open),
      nominations_close_at: response.festival.nominations_close_at ?? null,
    },
    is_staff_view: false,
    can_direct_edit: false,
    counts: response.counts,
    filters: {
      activities: response.filters.activities,
      categories: response.filters.categories,
      villages: response.filters.villages,
      village_options: response.filters.village_options ?? [],
    },
    rows: response.rows.map((row) => ({
      registration_id: row.registration_id,
      module_id: row.module_id,
      module_slug: row.module_slug,
      activity_name: row.activity_name,
      activity_name_hi: row.activity_name_hi,
      play_format: row.play_format,
      group_label: row.group_label,
      age_tier: row.age_tier,
      category_id: row.category_id,
      category_name: row.category_name,
      category_name_hi: row.category_name_hi,
      entry_type: row.entry_type,
      player_name: row.player_name,
      player_name_hi: row.player_name_hi ?? "",
      partner_team: row.needs_partner ? "" : row.partner_team,
      partner_team_hi: row.needs_partner ? "" : (row.partner_team_hi ?? ""),
      village_unit: row.village_unit,
      village_unit_hi: row.village_unit_hi ?? "",
      status: row.status,
      status_label: row.status_label,
      seed_number: row.seed_number,
      entry_fee_amount: row.entry_fee_amount ?? 0,
      effective_fee_billing_basis:
        row.effective_fee_billing_basis ??
        response.festival.fee_billing_basis ??
        "PER_ACTIVITY",
      needs_partner: row.needs_partner,
      is_locked_for_draw: row.is_locked_for_draw,
      pending_edits_count: row.pending_edits_count,
      public_intake_responses: Array.isArray(row.public_intake_responses)
        ? row.public_intake_responses.map((item) => ({
            key: item.key,
            label: item.label,
            label_hi: item.label_hi,
            value: item.value,
            value_label: item.value_label ?? "",
            value_label_hi: item.value_label_hi ?? "",
          }))
        : [],
      members: row.members.map((m) => ({
        member_id: m.member_id,
        team_member_id: m.team_member_id ?? null,
        display_name: m.display_name,
        display_name_hi: m.display_name_hi ?? "",
        village_unit: m.village_unit ?? "",
        village_unit_hi: m.village_unit_hi ?? "",
        is_unclaimed_guest: Boolean(m.is_unclaimed_guest),
        is_current_user: false,
        has_my_pending_claim: false,
      })),
    })),
  };
}

async function loadPublicOfflineSheet(
  festivalSlug: string,
  moduleSlug?: string,
  categoryId?: string,
): Promise<ParticipantSheetResponse | null> {
  const cached = await getMeta<ParticipantSheetResponse | null>(
    sheetCacheKey(festivalSlug, moduleSlug, categoryId),
    null,
  );
  if (cached && Array.isArray(cached.rows)) {
    return toPublicOfflineSnapshot({
      ...cached,
      is_staff_view: false,
      can_direct_edit: false,
    });
  }

  const festival = await localDb.festivals.where("slug").equals(festivalSlug).first();
  if (!festival) return null;

  const allModules = await localDb.modules.where("festival_id").equals(festival.id).toArray();
  const scopedModules = moduleSlug
    ? allModules.filter((m) => m.slug === moduleSlug || m.id === moduleSlug)
    : allModules;
  const moduleMap = new Map(scopedModules.map((m) => [m.id, m]));
  const moduleIds = scopedModules.map((m) => m.id);
  if (moduleIds.length === 0) return null;

  const allCategories = await localDb.categories.where("module_id").anyOf(moduleIds).toArray();
  const scopedCategories = categoryId
    ? allCategories.filter((c) => c.id === categoryId)
    : allCategories;
  const categoryIds = scopedCategories.map((c) => c.id);
  if (categoryIds.length === 0) return null;
  const categoryMap = new Map(scopedCategories.map((c) => [c.id, c]));

  const regs = await localDb.registrations.where("category_id").anyOf(categoryIds).toArray();
  const activeRegs = regs.filter(
    (r) => r.status === "REGISTERED" || r.status === "CHECKED_IN",
  );

  // Strictly public-safe offline fallback: NEVER attach staff_fields, notes, or private data.
  const rows: ParticipantSheetRow[] = activeRegs.map((reg) => {
    const cat = categoryMap.get(reg.category_id);
    const mod = cat ? moduleMap.get(cat.module_id) : undefined;
    const locked = mod?.live_status === "LIVE" || mod?.live_status === "COMPLETED";
    const teamMembers = Array.isArray(reg.team_members) ? reg.team_members : [];
    const sep = cat?.entry_type === "DOUBLES" ? " & " : ", ";
    const joinedMembers = teamMembers
      .map((tm) => tm.display_name)
      .filter(Boolean)
      .join(sep);
    const partnerTeam = teamMembers.length > 0 ? joinedMembers : "";

    return {
      registration_id: reg.id,
      module_id: mod?.id ?? "",
      module_slug: mod?.slug ?? "",
      activity_name: mod?.name ?? "",
      activity_name_hi: mod?.name_hi ?? "",
      play_format:
        cat?.entry_type === "DOUBLES"
          ? "Doubles"
          : cat?.entry_type === "TEAM"
            ? "Team"
            : "Singles",
      group_label: cat?.division?.name ?? cat?.gender_filter ?? "",
      age_tier: cat?.age_group_filter ?? "",
      category_id: cat?.id ?? reg.category_id,
      category_name: cat?.name ?? "",
      category_name_hi: cat?.name_hi ?? "",
      entry_type: (cat?.entry_type ?? "SOLO") as ParticipantSheetRow["entry_type"],
      player_name: reg.display_name,
      player_name_hi: "",
      partner_team: partnerTeam,
      partner_team_hi: "",
      village_unit: reg.village_unit ?? "",
      village_unit_hi: "",
      status: reg.status as ParticipantSheetRow["status"],
      status_label: reg.status,
      seed_number: reg.seed_number ?? null,
      entry_fee_amount: 0,
      effective_fee_billing_basis: "PER_ACTIVITY",
      needs_partner: Boolean(reg.needs_partner),
      is_locked_for_draw: locked,
      pending_edits_count: 0,
      public_intake_responses: [],
      members:
        teamMembers.length > 0
          ? teamMembers.map((tm) => ({
              member_id: tm.member_id ?? null,
              team_member_id: null,
              display_name: tm.display_name,
              display_name_hi: "",
              village_unit: tm.village_unit ?? "",
              village_unit_hi: "",
              is_unclaimed_guest: false,
              is_current_user: false,
              has_my_pending_claim: false,
            }))
          : [
              {
                member_id: reg.member_id ?? null,
                team_member_id: null,
                display_name: reg.display_name,
                display_name_hi: "",
                village_unit: reg.village_unit ?? "",
                village_unit_hi: "",
                is_unclaimed_guest: false,
                is_current_user: false,
                has_my_pending_claim: false,
              },
            ],
    };
  });

  const villageSet = new Set<string>();
  for (const row of rows) {
    if (row.village_unit.trim()) villageSet.add(row.village_unit.trim());
  }

  const lockedRows = rows.filter((r) => r.is_locked_for_draw).length;
  const filters: ParticipantSheetFilters = {
    activities: scopedModules.map((m) => ({
      id: m.id,
      slug: m.slug,
      name: m.name,
      name_hi: m.name_hi ?? "",
    })),
    categories: scopedCategories.map((c) => {
      const mod = moduleMap.get(c.module_id);
      return {
        id: c.id,
        module_id: c.module_id,
        name: c.name,
        name_hi: c.name_hi ?? "",
        entry_type: c.entry_type as ParticipantSheetRow["entry_type"],
        is_locked_for_draw:
          mod?.live_status === "LIVE" || mod?.live_status === "COMPLETED",
      };
    }),
    villages: [...villageSet].sort((a, b) => a.localeCompare(b)),
    village_options: [...villageSet]
      .sort((a, b) => a.localeCompare(b))
      .map((village) => ({
        value: village,
        name: village,
        name_hi: "",
      })),
  };

  return {
    festival: {
      id: festival.id,
      slug: festival.slug,
      title: festival.title,
      title_hi: festival.title_hi ?? "",
      status: festival.status as ParticipantSheetResponse["festival"]["status"],
      start_date: festival.start_date ?? null,
      end_date: festival.end_date ?? null,
      venue: festival.venue ?? "",
      venue_hi: festival.venue_hi ?? "",
      entries_close_at: festival.entries_close_at ?? null,
      public_intake_open: Boolean(festival.public_intake_open),
      fee_billing_basis: "PER_ACTIVITY",
      fee_instructions: "",
      fee_instructions_hi: "",
      payment_mode: "CASH_AT_VENUE",
      nominations_open: false,
      nominations_close_at: null,
    },
    is_staff_view: false,
    can_direct_edit: false,
    counts: {
      total_rows: rows.length,
      unlocked_rows: rows.length - lockedRows,
      locked_rows: lockedRows,
      looking_for_partner: rows.filter((r) => r.needs_partner).length,
    },
    filters,
    rows,
  };
}

function displayValue(val: string | number | null | undefined): string {
  if (val === null || val === undefined) return "—";
  const text = String(val).trim();
  return text || "—";
}

export function ParticipantSheet({
  festivalSlug,
  moduleSlug,
  categoryId,
  showActivityFilter = true,
  showCategoryFilter = true,
  hideStatusBanner = false,
  onCountsChange,
  onRowsLoaded,
}: {
  festivalSlug: string;
  moduleSlug?: string;
  categoryId?: string;
  showActivityFilter?: boolean;
  showCategoryFilter?: boolean;
  hideStatusBanner?: boolean;
  onCountsChange?: (counts: ParticipantSheetCounts) => void;
  onRowsLoaded?: (data: ParticipantSheetResponse) => void;
}) {
  const t = useTranslations("participantSheet");
  const replyError = useReplyError();
  const tClaim = useTranslations("identityClaim");
  const tReceipt = useTranslations("paymentReceipt");
  const tAdmin = useTranslations("adminDirectEdit");
  const locale = useLocale();
  const { session } = useAuth();
  const isSignedIn = Boolean(session.authenticated);

  const onCountsChangeRef = React.useRef(onCountsChange);
  const onRowsLoadedRef = React.useRef(onRowsLoaded);
  React.useEffect(() => {
    onCountsChangeRef.current = onCountsChange;
    onRowsLoadedRef.current = onRowsLoaded;
  }, [onCountsChange, onRowsLoaded]);

  const [data, setData] = React.useState<ParticipantSheetResponse | null>(null);
  const [myStatus, setMyStatus] = React.useState<MySheetStatusResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [isOfflineData, setIsOfflineData] = React.useState(false);

  const [viewMode, setViewMode] = React.useState<ViewMode>("cards");
  const [userChoseView, setUserChoseView] = React.useState(false);

  const [searchQuery, setSearchQuery] = React.useState("");
  const [selectedActivity, setSelectedActivity] = React.useState("");
  const [selectedCategory, setSelectedCategory] = React.useState("");
  const [selectedVillage, setSelectedVillage] = React.useState("");
  const [onlyLookingForPartner, setOnlyLookingForPartner] = React.useState(false);
  const [includeWithdrawn, setIncludeWithdrawn] = React.useState(false);
  const [visibleCount, setVisibleCount] = React.useState(PAGE_SIZE);

  const [expandedCards, setExpandedCards] = React.useState<Record<string, boolean>>({});
  const [expandedStaffRows, setExpandedStaffRows] = React.useState<Record<string, boolean>>({});
  const [editingRow, setEditingRow] = React.useState<ParticipantSheetRow | null>(null);
  const [directEditingRow, setDirectEditingRow] = React.useState<ParticipantSheetRow | null>(null);
  const [claimingRow, setClaimingRow] = React.useState<ParticipantSheetRow | null>(null);
  const [receiptRow, setReceiptRow] = React.useState<ParticipantSheetRow | null>(null);
  const [receiptSheetOpen, setReceiptSheetOpen] = React.useState(false);

  React.useEffect(() => {
    if (userChoseView || typeof window === "undefined") return;
    if (window.matchMedia("(min-width: 1024px)").matches) {
      setViewMode("sheet");
    }
  }, [userChoseView]);

  const loadSheet = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    const tryOfflineFallback = async (fallbackError: string) => {
      const offlineSheet = await loadPublicOfflineSheet(
        festivalSlug,
        moduleSlug,
        categoryId,
      );
      if (offlineSheet) {
        setData(offlineSheet);
        setIsOfflineData(true);
        onCountsChangeRef.current?.(offlineSheet.counts);
        onRowsLoadedRef.current?.(offlineSheet);
      } else {
        setError(fallbackError);
      }
    };
    try {
      const res = await fetchParticipantSheet(festivalSlug, {
        module: moduleSlug || undefined,
        category: categoryId || undefined,
        include_withdrawn: includeWithdrawn || undefined,
      });
      if (res.ok && res.data) {
        setData(res.data);
        setIsOfflineData(false);
        if (!includeWithdrawn) {
          void setMeta(
            sheetCacheKey(festivalSlug, moduleSlug, categoryId),
            toPublicOfflineSnapshot(res.data),
          ).catch(() => {});
        }
        onCountsChangeRef.current?.(res.data.counts);
        onRowsLoadedRef.current?.(res.data);
        return;
      }
      if (
        (typeof navigator !== "undefined" && !navigator.onLine) ||
        res.status === 0 ||
        res.status >= 500
      ) {
        await tryOfflineFallback(res.status >= 500 ? t("loadError") : t("offlineEmpty"));
        return;
      }
      setError(replyError(res, t("loadError")));
    } catch {
      await tryOfflineFallback(t("offlineEmpty"));
    } finally {
      setLoading(false);
    }
  }, [festivalSlug, moduleSlug, categoryId, includeWithdrawn, t, replyError]);

  /** Only the signed-in member's own entries, so the receipt form can skip what they have paid. */
  const ownPaymentStatuses = React.useMemo(
    () =>
      Object.fromEntries(
        (myStatus?.my_entries ?? []).map((e) => [e.registration_id, e.payment_status as string]),
      ),
    [myStatus],
  );

  const loadMyStatus = React.useCallback(async () => {
    if (!isSignedIn) {
      setMyStatus(null);
      return;
    }
    try {
      const res = await fetchMySheetStatus(festivalSlug);
      if (res.ok && res.data) {
        setMyStatus(res.data);
      }
    } catch {
      // Strictly never cache personal status strip in public offline store.
    }
  }, [festivalSlug, isSignedIn]);

  React.useEffect(() => {
    void loadSheet();
  }, [loadSheet]);

  React.useEffect(() => {
    void loadMyStatus();
  }, [loadMyStatus]);

  React.useEffect(() => {
    setSelectedActivity("");
    setSelectedCategory("");
    setSelectedVillage("");
    setOnlyLookingForPartner(false);
  }, [moduleSlug, categoryId]);

  React.useEffect(() => {
    setVisibleCount(PAGE_SIZE);
  }, [
    searchQuery,
    selectedActivity,
    selectedCategory,
    selectedVillage,
    onlyLookingForPartner,
    moduleSlug,
    categoryId,
  ]);

  const categoryOptions = React.useMemo(() => {
    const all = data?.filters.categories ?? [];
    if (!selectedActivity) return all;
    const act = data?.filters.activities.find(
      (a) => a.id === selectedActivity || a.slug === selectedActivity,
    );
    return act ? all.filter((c) => c.module_id === act.id) : all;
  }, [data, selectedActivity]);

  const villageOptions = React.useMemo(() => {
    const opts = data?.filters.village_options ?? [];
    if (opts.length > 0) return opts;
    return (data?.filters.villages ?? []).map((village) => ({
      value: village,
      name: village,
      name_hi: "",
    }));
  }, [data]);

  const filteredRows = React.useMemo(() => {
    const rows = data?.rows ?? [];
    const q = searchQuery.trim().toLocaleLowerCase();
    const villageNeedle = selectedVillage.trim().toLocaleLowerCase();
    return rows.filter((row) => {
      if (
        selectedActivity &&
        row.module_id !== selectedActivity &&
        row.module_slug !== selectedActivity
      ) {
        return false;
      }
      if (selectedCategory && row.category_id !== selectedCategory) {
        return false;
      }
      if (villageNeedle) {
        const selectedOption = villageOptions.find(
          (opt) => opt.value.trim().toLocaleLowerCase() === villageNeedle,
        );
        const needles = new Set(
          [
            villageNeedle,
            selectedOption?.name?.trim().toLocaleLowerCase() ?? "",
            selectedOption?.name_hi?.trim().toLocaleLowerCase() ?? "",
          ].filter(Boolean),
        );
        const villageTokens = [
          row.village_unit,
          row.village_unit_hi,
          ...row.members.flatMap((m) => [m.village_unit, m.village_unit_hi]),
        ]
          .filter(Boolean)
          .flatMap((val) => val.split(/[,/]/))
          .map((token) => token.trim().toLocaleLowerCase())
          .filter(Boolean);
        const matchesVillage = villageTokens.some((token) => needles.has(token));
        if (!matchesVillage) return false;
      }
      if (onlyLookingForPartner && !row.needs_partner) {
        return false;
      }
      if (!q) return true;
      const haystack = [
        row.player_name,
        row.player_name_hi,
        row.partner_team,
        row.partner_team_hi,
        row.village_unit,
        row.village_unit_hi,
        row.activity_name,
        row.activity_name_hi,
        row.category_name,
        row.category_name_hi,
        ...row.members.flatMap((m) => [
          m.display_name,
          m.display_name_hi,
          m.village_unit,
          m.village_unit_hi,
        ]),
      ]
        .join(" ")
        .toLocaleLowerCase();
      return haystack.includes(q);
    });
  }, [
    data,
    villageOptions,
    searchQuery,
    selectedActivity,
    selectedCategory,
    selectedVillage,
    onlyLookingForPartner,
  ]);

  const visibleRows = React.useMemo(
    () => filteredRows.slice(0, visibleCount),
    [filteredRows, visibleCount],
  );

  const hasActiveFilters = Boolean(
    searchQuery.trim() ||
      selectedActivity ||
      selectedCategory ||
      selectedVillage ||
      onlyLookingForPartner,
  );

  const clearFilters = () => {
    setSearchQuery("");
    setSelectedActivity("");
    setSelectedCategory("");
    setSelectedVillage("");
    setOnlyLookingForPartner(false);
  };

  const handleToggleCard = (regId: string) => {
    setExpandedCards((prev) => ({ ...prev, [regId]: !prev[regId] }));
  };

  const handleToggleStaffRow = (regId: string) => {
    setExpandedStaffRows((prev) => ({ ...prev, [regId]: !prev[regId] }));
  };

  const peerTargetRow = directEditingRow ?? editingRow;
  const availablePartnerPeers = React.useMemo(() => {
    if (!peerTargetRow || peerTargetRow.entry_type !== "DOUBLES") return [];
    const rows = data?.rows ?? [];
    return rows.filter(
      (candidate) =>
        candidate.registration_id !== peerTargetRow.registration_id &&
        candidate.entry_type === "DOUBLES" &&
        candidate.category_id === peerTargetRow.category_id &&
        candidate.needs_partner &&
        !candidate.is_locked_for_draw &&
        (candidate.status === "REGISTERED" || candidate.status === "CHECKED_IN") &&
        candidate.members.length === 1,
    );
  }, [data, peerTargetRow]);

  const handleSuggestionSubmitted = () => {
    if (!editingRow) return;
    const regId = editingRow.registration_id;
    setData((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        rows: prev.rows.map((r) =>
          r.registration_id === regId
            ? { ...r, pending_edits_count: r.pending_edits_count + 1 }
            : r,
        ),
      };
    });
    void loadMyStatus();
  };

  const handleClaimSubmitted = (_receipt: unknown, targetMemberId: string) => {
    setData((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        rows: prev.rows.map((r) => ({
          ...r,
          members: r.members.map((m) =>
            m.member_id === targetMemberId
              ? { ...m, has_my_pending_claim: true }
              : m,
          ),
        })),
      };
    });
    void loadMyStatus();
  };

  const formatPaymentStatus = (
    statusVal: EntryPaymentDisplayStatusEnum | undefined,
  ): string => {
    switch (statusVal) {
      case "FREE":
        return t("paymentFree");
      case "VERIFIED":
        return t("paymentVerified");
      case "PENDING":
        return t("paymentPending");
      case "REJECTED":
        return t("paymentRejected");
      default:
        return t("paymentUnverified");
    }
  };

  const formatFeeAmount = (amount: number | undefined): string => {
    if (!amount || amount <= 0) return t("freeBadge");
    return t("feeAmountLabel", { amount });
  };

  const formatStatusLabel = (status: string): string => {
    switch (status.toUpperCase()) {
      case "REGISTERED":
        return t("statusRegistered");
      case "CHECKED_IN":
        return t("statusCheckedIn");
      case "WITHDRAWN":
        return t("statusWithdrawn");
      case "DISQUALIFIED":
        return t("statusDisqualified");
      case "WAITLISTED":
        return t("statusWaitlisted");
      default:
        return t("openBadge");
    }
  };

  const isStaffView = Boolean(data?.is_staff_view && !isOfflineData);
  const canDirectEdit = Boolean(data?.can_direct_edit && !isOfflineData);
  // Spec 032 FR-008: cash at the venue needs no photo.
  const asksForPhotos = Boolean(data) && data?.festival.payment_mode !== "CASH_AT_VENUE";
  const hasAnyPaidFee = Boolean(
    data?.rows.some((r) => (r.entry_fee_amount ?? 0) > 0),
  );
  const feeInstructionsText = data
    ? pick(
        locale,
        data.festival.fee_instructions,
        data.festival.fee_instructions_hi,
      )
    : "";
  const counts = data?.counts ?? {
    total_rows: 0,
    unlocked_rows: 0,
    locked_rows: 0,
    looking_for_partner: 0,
  };

  const statusTone =
    counts.total_rows > 0 && counts.unlocked_rows === 0
      ? "all_locked"
      : counts.locked_rows > 0 && counts.unlocked_rows > 0
        ? "partial"
        : "open";

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-20 animate-pulse rounded-xl border border-border bg-secondary/50" />
        <div className="h-12 animate-pulse rounded-xl border border-border bg-secondary/50" />
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="h-32 animate-pulse rounded-xl border border-border bg-secondary/50" />
          <div className="h-32 animate-pulse rounded-xl border border-border bg-secondary/50" />
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="space-y-4 rounded-xl border border-border bg-card p-6 text-center">
        <p className="text-base text-foreground">{error || t("loadError")}</p>
        <Button
          type="button"
          variant="outline"
          onClick={() => void loadSheet()}
          className="min-h-12 text-base"
        >
          {t("retry")}
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {isOfflineData ? (
        <div
          role="status"
          className="flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-base text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100"
        >
          <WifiOff className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          <span>{t("offlineBanner")}</span>
        </div>
      ) : null}

      {/* Source-of-truth status banner */}
      {!hideStatusBanner ? (
        <div
          className={cn(
            "flex flex-col gap-3 rounded-2xl border p-4 sm:flex-row sm:items-center sm:justify-between",
            statusTone === "all_locked"
              ? "border-border bg-secondary/60 text-foreground"
              : statusTone === "partial"
                ? "border-amber-300 bg-amber-50 text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100"
                : "border-emerald-200 bg-emerald-50 text-emerald-950 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-100",
          )}
        >
          <div className="flex min-w-0 flex-1 items-start gap-3">
            {statusTone === "all_locked" ? (
              <Lock className="mt-1 h-5 w-5 shrink-0" aria-hidden="true" />
            ) : (
              <Unlock className="mt-1 h-5 w-5 shrink-0" aria-hidden="true" />
            )}
            <div className="min-w-0 flex-1 space-y-1">
              <div className="flex items-center gap-1">
                <p className="text-base font-bold leading-snug">
                  {statusTone === "all_locked"
                    ? t("statusAllLockedTitle")
                    : statusTone === "partial"
                      ? t("statusPartialLockedTitle")
                      : t("statusOpenTitle")}
                </p>
                <InfoTip
                  label={t("statusInfoLabel")}
                  title={t("statusInfoTitle")}
                >
                  <p>{t("statusInfoBody")}</p>
                </InfoTip>
              </div>
              <p className="text-base leading-relaxed opacity-90">
                {statusTone === "all_locked"
                  ? t("statusAllLockedBody")
                  : statusTone === "partial"
                    ? t("statusPartialLockedBody", {
                        unlocked: counts.unlocked_rows,
                        locked: counts.locked_rows,
                      })
                    : t("statusOpenBody")}
              </p>
            </div>
          </div>

          {data.festival.public_intake_open ? (
            <Button
              asChild
              variant="outline"
              className="min-h-12 shrink-0 bg-card text-base text-foreground"
            >
              <Link href={`/events/${encodeURIComponent(festivalSlug)}/register`}>
                <UserPlus className="h-5 w-5" aria-hidden="true" />
                {t("missingAddEntry")}
              </Link>
            </Button>
          ) : null}
        </div>
      ) : null}

      {/* Festival bilingual entry fee instructions banner (public config only) */}
      {feeInstructionsText ? (
        <div className="space-y-1 rounded-2xl border border-primary/25 bg-primary/5 p-4 text-base text-foreground">
          <p className="font-bold">{t("feeInstructionsHeading")}</p>
          <p className="whitespace-pre-wrap break-words leading-relaxed">
            {feeInstructionsText}
          </p>
          {hasAnyPaidFee ? (
            <p className="text-base text-muted-foreground">
              {data.festival.fee_billing_basis === "PER_ENTRY"
                ? t("billingBasisPerEntry")
                : data.festival.fee_billing_basis === "PER_TEAM"
                  ? t("billingBasisPerTeam")
                  : t("billingBasisPerActivity")}
            </p>
          ) : null}
        </div>
      ) : null}

      {/* Personal "My Entries & Status" strip (signed-in users only, never cached publicly) */}
      {isSignedIn && !isOfflineData ? (
        <MySheetStatusStrip
          status={myStatus}
          feeInstructions={data.festival.fee_instructions}
          feeInstructionsHi={data.festival.fee_instructions_hi}
          asksForPhotos={asksForPhotos}
          onUploadReceipt={() => {
            const firstMyRegId = myStatus?.my_entries[0]?.registration_id;
            const matchedRow = firstMyRegId
              ? data.rows.find((r) => r.registration_id === firstMyRegId) ?? null
              : null;
            setReceiptRow(matchedRow);
            setReceiptSheetOpen(true);
          }}
        />
      ) : null}

      {/* Staff view indicator */}
      {isStaffView ? (
        <div className="flex items-center gap-2 rounded-xl border border-primary/30 bg-primary/5 px-4 py-3 text-base text-foreground">
          <Users className="h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
          <span>{t("staffViewNotice")}</span>
        </div>
      ) : null}

      {/* Controls: Search, Filters & View Mode toggle */}
      <div className="space-y-3 rounded-2xl border border-border bg-card p-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <div className="relative flex-1">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-muted-foreground"
              aria-hidden="true"
            />
            <Input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={t("searchPlaceholder")}
              aria-label={t("searchPlaceholder")}
              className="min-h-12 pl-11 pr-12 text-base"
            />
            {searchQuery ? (
              <button
                type="button"
                aria-label={t("clearSearch")}
                onClick={() => setSearchQuery("")}
                className="absolute right-0 top-0 inline-flex min-h-12 min-w-12 items-center justify-center rounded-r-lg text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            ) : null}
          </div>

          <div className="flex items-center gap-1">
            <div
              role="group"
              aria-label={t("viewToggleLabel")}
              className="grid flex-1 grid-cols-2 rounded-xl border border-border bg-secondary p-1 sm:flex-none"
            >
              <button
                type="button"
                aria-pressed={viewMode === "cards"}
                onClick={() => {
                  setUserChoseView(true);
                  setViewMode("cards");
                }}
                className={cn(
                  "inline-flex min-h-12 items-center justify-center gap-2 rounded-lg px-4 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  viewMode === "cards"
                    ? "bg-card text-foreground shadow-xs"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                <LayoutGrid className="h-5 w-5 shrink-0" aria-hidden="true" />
                <span>{t("cardView")}</span>
              </button>
              <button
                type="button"
                aria-pressed={viewMode === "sheet"}
                onClick={() => {
                  setUserChoseView(true);
                  setViewMode("sheet");
                }}
                className={cn(
                  "inline-flex min-h-12 items-center justify-center gap-2 rounded-lg px-4 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  viewMode === "sheet"
                    ? "bg-card text-foreground shadow-xs"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                <Table2 className="h-5 w-5 shrink-0" aria-hidden="true" />
                <span>{t("sheetView")}</span>
              </button>
            </div>
            <InfoTip label={t("viewInfoLabel")} title={t("viewInfoTitle")}>
              <p>{t("viewInfoBody")}</p>
            </InfoTip>
          </div>
        </div>

        <p className="text-base text-muted-foreground">
          {t("searchBilingualHint")}
        </p>

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {showActivityFilter && data.filters.activities.length > 1 ? (
            <select
              value={selectedActivity}
              onChange={(e) => {
                setSelectedActivity(e.target.value);
                setSelectedCategory("");
              }}
              aria-label={t("filterActivity")}
              className="flex min-h-12 w-full rounded-lg border border-input bg-background px-3 py-2 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <option value="">{t("allActivities")}</option>
              {data.filters.activities.map((act) => (
                <option key={act.id} value={act.id}>
                  {pickField(locale, act, "name")}
                </option>
              ))}
            </select>
          ) : null}

          {showCategoryFilter && categoryOptions.length > 1 ? (
            <select
              value={selectedCategory}
              onChange={(e) => setSelectedCategory(e.target.value)}
              aria-label={t("filterCategory")}
              className="flex min-h-12 w-full rounded-lg border border-input bg-background px-3 py-2 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <option value="">{t("allCategories")}</option>
              {categoryOptions.map((cat) => (
                <option key={cat.id} value={cat.id}>
                  {pickField(locale, cat, "name")}
                </option>
              ))}
            </select>
          ) : null}

          {villageOptions.length > 0 ? (
            <select
              value={selectedVillage}
              onChange={(e) => setSelectedVillage(e.target.value)}
              aria-label={t("filterVillage")}
              className="flex min-h-12 w-full rounded-lg border border-input bg-background px-3 py-2 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <option value="">{t("allVillages")}</option>
              {villageOptions.map((option) => (
                <option key={option.value} value={option.value}>
                  {pickField(locale, option, "name")}
                </option>
              ))}
            </select>
          ) : null}

          {counts.looking_for_partner > 0 ? (
            <button
              type="button"
              aria-pressed={onlyLookingForPartner}
              onClick={() => setOnlyLookingForPartner((prev) => !prev)}
              className={cn(
                "inline-flex min-h-12 items-center justify-center rounded-lg border px-4 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                onlyLookingForPartner
                  ? "border-primary bg-primary text-primary-foreground"
                  : "border-input bg-background text-foreground hover:bg-secondary",
              )}
            >
              {t("lookingForPartnerFilter", {
                count: counts.looking_for_partner,
              })}
            </button>
          ) : null}

          {canDirectEdit ? (
            <button
              type="button"
              aria-pressed={includeWithdrawn}
              onClick={() => setIncludeWithdrawn((prev) => !prev)}
              className={cn(
                "inline-flex min-h-12 items-center justify-center rounded-lg border px-4 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                includeWithdrawn
                  ? "border-primary bg-primary text-primary-foreground"
                  : "border-input bg-background text-foreground hover:bg-secondary",
              )}
            >
              {tAdmin("showWithdrawnToggle")}
            </button>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-base text-muted-foreground">
          <span>
            {t("showingCount", {
              shown: filteredRows.length,
              total: data.rows.length,
            })}
          </span>
          <div className="flex flex-wrap items-center gap-2">
            {hasActiveFilters ? (
              <Button
                type="button"
                variant="ghost"
                onClick={clearFilters}
                className="min-h-12 text-base"
              >
                {t("clearFilters")}
              </Button>
            ) : null}
            <Button
              asChild
              variant="outline"
              className="min-h-12 text-base"
            >
              <Link
                href={`/events/${encodeURIComponent(festivalSlug)}/participants/print`}
              >
                <Printer className="h-5 w-5" aria-hidden="true" />
                {t("printVerificationList")}
              </Link>
            </Button>
            {isStaffView ? (
              <Button
                asChild
                variant="outline"
                className="min-h-12 text-base"
              >
                <Link
                  href={`/work/events/${encodeURIComponent(festivalSlug)}/print-checkin`}
                >
                  <Printer className="h-5 w-5" aria-hidden="true" />
                  {t("printCheckInSheet")}
                </Link>
              </Button>
            ) : null}
          </div>
        </div>
      </div>

      {/* Empty state */}
      {filteredRows.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-border bg-card p-8 text-center">
          <p className="text-base font-semibold text-foreground">
            {hasActiveFilters ? t("noMatchesTitle") : t("emptyTitle")}
          </p>
          <p className="mt-2 text-base text-muted-foreground">
            {hasActiveFilters ? t("noMatchesBody") : t("emptyBody")}
          </p>
          {hasActiveFilters ? (
            <Button
              type="button"
              variant="outline"
              onClick={clearFilters}
              className="mt-4 min-h-12 text-base"
            >
              {t("clearFilters")}
            </Button>
          ) : null}
        </div>
      ) : viewMode === "cards" ? (
        /* Card View (zero horizontal overflow on mobile phones) */
        <div className="grid gap-3 sm:grid-cols-2">
          {visibleRows.map((row) => {
            const expanded = Boolean(expandedCards[row.registration_id]);
            const activityLabel = pickField(locale, row, "activity_name");
            const categoryLabel = pickField(locale, row, "category_name");
            const playerLabel = pickField(locale, row, "player_name");
            const partnerLabel = pickField(locale, row, "partner_team");
            const villageLabel = pickField(locale, row, "village_unit");

            return (
              <article
                key={row.registration_id}
                className="overflow-hidden rounded-2xl border border-border bg-card"
              >
                <button
                  type="button"
                  aria-expanded={expanded}
                  onClick={() => handleToggleCard(row.registration_id)}
                  className="flex min-h-12 w-full items-start justify-between gap-3 p-4 text-left transition-colors hover:bg-secondary/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
                >
                  <div className="min-w-0 flex-1 space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="break-words text-base font-bold text-foreground">
                        {playerLabel}
                      </h3>
                      {row.seed_number != null ? (
                        <Badge variant="outline" className="text-sm">
                          #{row.seed_number}
                        </Badge>
                      ) : null}
                    </div>

                    {villageLabel ? (
                      <p className="break-words text-base text-muted-foreground">
                        {villageLabel}
                      </p>
                    ) : null}

                    <div className="flex flex-wrap gap-1.5">
                      {row.members.some((m) => m.is_current_user) ? (
                        <Badge variant="sports" className="text-base">
                          {tClaim("youBadge")}
                        </Badge>
                      ) : row.members.some((m) => m.has_my_pending_claim) ? (
                        <Badge variant="preview" className="text-base">
                          {tClaim("claimPendingBadge")}
                        </Badge>
                      ) : null}
                      {row.status === "WITHDRAWN" ? (
                        <Badge variant="outline" className="text-base">
                          {tAdmin("withdrawnBadge")}
                        </Badge>
                      ) : row.status === "DISQUALIFIED" ? (
                        <Badge variant="outline" className="text-base">
                          {tAdmin("disqualifiedBadge")}
                        </Badge>
                      ) : null}
                      {showActivityFilter && activityLabel ? (
                        <Badge variant="secondary" className="text-sm">
                          {activityLabel}
                        </Badge>
                      ) : null}
                      {categoryLabel ? (
                        <Badge variant="outline" className="text-sm">
                          {categoryLabel}
                        </Badge>
                      ) : null}
                      {row.needs_partner ? (
                        <Badge variant="preview" className="text-sm">
                          {t("lookingForPartnerBadge")}
                        </Badge>
                      ) : partnerLabel ? (
                        <Badge variant="secondary" className="max-w-full break-words text-sm">
                          {partnerLabel}
                        </Badge>
                      ) : null}
                      {row.pending_edits_count > 0 ? (
                        <Badge variant="preview" className="text-sm">
                          {t("pendingReviewBadge")}
                        </Badge>
                      ) : null}
                      {row.is_locked_for_draw ? (
                        <Badge variant="secondary" className="text-base">
                          <Lock className="h-4 w-4" aria-hidden="true" />
                          {t("lockedBadge")}
                        </Badge>
                      ) : (
                        <Badge variant="sports" className="text-base">
                          {formatStatusLabel(row.status)}
                        </Badge>
                      )}
                    </div>
                  </div>
                  <span className="mt-1 shrink-0 text-muted-foreground">
                    {expanded ? (
                      <ChevronUp className="h-5 w-5" aria-hidden="true" />
                    ) : (
                      <ChevronDown className="h-5 w-5" aria-hidden="true" />
                    )}
                  </span>
                </button>

                {expanded ? (
                  <div className="space-y-4 border-t border-border bg-secondary/20 p-4">
                    <dl className="grid grid-cols-1 gap-x-4 gap-y-3 text-base min-[420px]:grid-cols-2">
                      <div>
                        <dt className="text-base font-semibold text-muted-foreground">
                          {t("colActivity")}
                        </dt>
                        <dd className="break-words text-foreground">
                          {displayValue(activityLabel)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-base font-semibold text-muted-foreground">
                          {t("colPlayFormat")}
                        </dt>
                        <dd className="break-words text-foreground">
                          {displayValue(row.play_format)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-base font-semibold text-muted-foreground">
                          {t("colGroup")}
                        </dt>
                        <dd className="break-words text-foreground">
                          {displayValue(row.group_label)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-base font-semibold text-muted-foreground">
                          {t("colAgeTier")}
                        </dt>
                        <dd className="break-words text-foreground">
                          {displayValue(row.age_tier)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-base font-semibold text-muted-foreground">
                          {t("colCategory")}
                        </dt>
                        <dd className="break-words text-foreground">
                          {displayValue(categoryLabel)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-base font-semibold text-muted-foreground">
                          {t("colPlayerName")}
                        </dt>
                        <dd className="break-words text-foreground">
                          {displayValue(playerLabel)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-base font-semibold text-muted-foreground">
                          {t("colPartnerTeam")}
                        </dt>
                        <dd className="break-words text-foreground">
                          {row.needs_partner
                            ? t("lookingForPartnerBadge")
                            : displayValue(partnerLabel)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-base font-semibold text-muted-foreground">
                          {t("colVillage")}
                        </dt>
                        <dd className="break-words text-foreground">
                          {displayValue(villageLabel)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-base font-semibold text-muted-foreground">
                          {t("colStatus")}
                        </dt>
                        <dd className="break-words text-foreground">
                          {formatStatusLabel(row.status)}
                        </dd>
                      </div>
                      {hasAnyPaidFee ? (
                        <div>
                          <dt className="text-base font-semibold text-muted-foreground">
                            {t("colEntryFee")}
                          </dt>
                          <dd className="break-words text-foreground">
                            {formatFeeAmount(row.entry_fee_amount)}
                          </dd>
                        </div>
                      ) : null}
                    </dl>

                    {Array.isArray(row.public_intake_responses) &&
                    row.public_intake_responses.length > 0 ? (
                      <div className="space-y-1.5 rounded-xl border border-border bg-card p-3">
                        <p className="text-base font-bold text-foreground">
                          {t("publicIntakeResponsesHeading")}
                        </p>
                        <dl className="grid grid-cols-1 gap-x-4 gap-y-2 text-base min-[420px]:grid-cols-2">
                          {row.public_intake_responses.map((item) => (
                            <div key={item.key}>
                              <dt className="text-base font-semibold text-muted-foreground">
                                {pick(locale, item.label, item.label_hi)}
                              </dt>
                              <dd className="break-words text-foreground">
                                {displayValue(answerValue(locale, item))}
                              </dd>
                            </div>
                          ))}
                        </dl>
                      </div>
                    ) : null}

                    {isStaffView && row.staff_fields ? (
                      <div className="space-y-3 rounded-xl border border-primary/25 bg-card p-3">
                        <p className="text-base font-bold text-primary">
                          {t("staffFieldsHeading")}
                        </p>
                        <dl className="grid grid-cols-1 gap-x-4 gap-y-2 text-base min-[420px]:grid-cols-2">
                          <div>
                            <dt className="text-base font-semibold text-muted-foreground">
                              {t("colGender")}
                            </dt>
                            <dd className="break-words text-foreground">
                              {displayValue(row.staff_fields.gender)}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-base font-semibold text-muted-foreground">
                              {t("colAge")}
                            </dt>
                            <dd className="text-foreground">
                              {displayValue(row.staff_fields.age)}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-base font-semibold text-muted-foreground">
                              {t("colDob")}
                            </dt>
                            <dd className="text-foreground">
                              {displayValue(row.staff_fields.date_of_birth)}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-base font-semibold text-muted-foreground">
                              {t("colFatherSpouse")}
                            </dt>
                            <dd className="break-words text-foreground">
                              {displayValue(row.staff_fields.father_or_spouse_name)}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-base font-semibold text-muted-foreground">
                              {t("colPhone")}
                            </dt>
                            <dd className="break-words text-foreground">
                              {displayValue(row.staff_fields.phone)}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-base font-semibold text-muted-foreground">
                              {t("colDistrict")}
                            </dt>
                            <dd className="break-words text-foreground">
                              {displayValue(row.staff_fields.district)}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-base font-semibold text-muted-foreground">
                              {t("colEmail")}
                            </dt>
                            <dd className="break-words text-foreground">
                              {displayValue(row.staff_fields.email)}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-base font-semibold text-muted-foreground">
                              {t("colPaymentStatus")}
                            </dt>
                            <dd className="break-words text-foreground">
                              {formatPaymentStatus(row.staff_fields.payment_status)}
                            </dd>
                          </div>
                          <div>
                            <dt className="text-base font-semibold text-muted-foreground">
                              {t("colFeeDue")}
                            </dt>
                            <dd className="break-words text-foreground">
                              {row.staff_fields.payment_status === "FREE"
                                ? t("freeBadge")
                                : t("feeAmountLabel", {
                                    amount: row.staff_fields.fee_due ?? 0,
                                  })}
                            </dd>
                          </div>
                          <div className="min-[420px]:col-span-2">
                            <dt className="text-base font-semibold text-muted-foreground">
                              {t("colPaymentNote")}
                            </dt>
                            <dd className="whitespace-pre-wrap break-words text-foreground">
                              {displayValue(row.staff_fields.payment_note)}
                            </dd>
                          </div>
                          <div className="min-[420px]:col-span-2">
                            <dt className="text-base font-semibold text-muted-foreground">
                              {t("colNotes")}
                            </dt>
                            <dd className="whitespace-pre-wrap break-words text-foreground">
                              {displayValue(row.staff_fields.notes)}
                            </dd>
                          </div>
                          {row.staff_fields.rules_declaration_accepted_at ? (
                            <div className="min-[420px]:col-span-2">
                              <dt className="text-base font-semibold text-muted-foreground">
                                {t("rulesDeclarationAccepted")}
                              </dt>
                              <dd className="text-foreground">
                                {t("yesLabel")}
                              </dd>
                            </div>
                          ) : null}
                        </dl>

                        {Array.isArray(row.staff_fields.custom_intake_responses) &&
                        row.staff_fields.custom_intake_responses.length > 0 ? (
                          <div className="space-y-2 border-t border-border pt-3">
                            <p className="text-base font-bold text-primary">
                              {t("staffIntakeResponsesHeading")}
                            </p>
                            <dl className="grid grid-cols-1 gap-x-4 gap-y-2 text-base min-[420px]:grid-cols-2">
                              {row.staff_fields.custom_intake_responses.map((item) => (
                                <div key={item.key}>
                                  <dt className="text-base font-semibold text-muted-foreground">
                                    {pick(locale, item.label, item.label_hi)}
                                  </dt>
                                  <dd className="break-words text-foreground">
                                    {displayValue(answerValue(locale, item))}
                                  </dd>
                                </div>
                              ))}
                            </dl>
                          </div>
                        ) : null}

                        {row.staff_members && row.staff_members.length > 1 ? (
                          <div className="space-y-2 border-t border-border pt-3">
                            <p className="text-base font-bold text-foreground">
                              {t("staffMembersHeading")}
                            </p>
                            {row.staff_members.map((member, memberIdx) => {
                              const memberName = pickField(locale, member, "display_name");
                              const memberVillage = pickField(locale, member, "village_unit");
                              return (
                                <div
                                  key={member.member_id ?? `guest-${memberIdx}`}
                                  className="rounded-lg border border-border bg-secondary/30 p-3 text-base"
                                >
                                  <p className="font-semibold text-foreground">
                                    {memberName}
                                    {memberVillage ? ` · ${memberVillage}` : ""}
                                  </p>
                                  <p className="mt-1 break-words text-base text-muted-foreground">
                                    {[
                                      member.gender,
                                      member.age != null ? String(member.age) : "",
                                      member.date_of_birth,
                                      member.father_or_spouse_name,
                                      member.phone,
                                      member.district,
                                      member.email,
                                      `${t("colPaymentStatus")}: ${formatPaymentStatus(member.payment_status)}`,
                                      `${t("colFeeDue")}: ${
                                        member.payment_status === "FREE"
                                          ? t("freeBadge")
                                          : t("feeAmountLabel", {
                                              amount: member.fee_due ?? 0,
                                            })
                                      }`,
                                      member.payment_note
                                        ? `${t("colPaymentNote")}: ${member.payment_note}`
                                        : "",
                                    ]
                                      .filter(Boolean)
                                      .join(" · ") || "—"}
                                  </p>
                                </div>
                              );
                            })}
                          </div>
                        ) : null}
                      </div>
                    ) : null}

                    <div className="space-y-2">
                      {canDirectEdit ? (
                        <Button
                          type="button"
                          onClick={() => setDirectEditingRow(row)}
                          className="min-h-12 w-full bg-primary text-base font-semibold text-primary-foreground shadow-sm hover:bg-primary/90"
                        >
                          <Pencil className="h-5 w-5" aria-hidden="true" />
                          {tAdmin("editButton")}
                        </Button>
                      ) : (
                        <Button
                          type="button"
                          variant={row.is_locked_for_draw ? "secondary" : "default"}
                          disabled={row.is_locked_for_draw}
                          onClick={() => setEditingRow(row)}
                          className={cn(
                            "min-h-12 w-full text-base font-semibold",
                            row.is_locked_for_draw
                              ? "bg-secondary text-muted-foreground"
                              : "bg-primary text-primary-foreground shadow-sm hover:bg-primary/90",
                          )}
                        >
                          {row.is_locked_for_draw ? (
                            <>
                              <Lock className="h-5 w-5" aria-hidden="true" />
                              {t("lockedBadge")}
                            </>
                          ) : (
                            <>
                              <PencilLine className="h-5 w-5" aria-hidden="true" />
                              {t("suggestEdit")}
                            </>
                          )}
                        </Button>
                      )}

                      <div className="flex flex-wrap items-center gap-2">
                        {row.members.some(
                          (m) => m.is_unclaimed_guest && !m.has_my_pending_claim,
                        ) &&
                        !row.members.some((m) => m.is_current_user) &&
                        !isOfflineData ? (
                          <div className="flex min-w-0 flex-1 items-center gap-1">
                            <Button
                              type="button"
                              variant="outline"
                              onClick={() => setClaimingRow(row)}
                              className="min-h-12 flex-1 bg-card text-base text-foreground"
                            >
                              <UserCheck className="h-5 w-5" aria-hidden="true" />
                              {tClaim("itsMeButton")}
                            </Button>
                            <InfoTip
                              label={tClaim("infoLabel")}
                              title={tClaim("infoTitle")}
                            >
                              <p>{tClaim("infoBody")}</p>
                            </InfoTip>
                          </div>
                        ) : null}

                        {(row.status === "REGISTERED" ||
                          row.status === "CHECKED_IN") &&
                        !isOfflineData &&
                        asksForPhotos ? (
                          <Button
                            type="button"
                            variant="outline"
                            onClick={() => {
                              setReceiptRow(row);
                              setReceiptSheetOpen(true);
                            }}
                            className="min-h-12 flex-1 bg-card text-base text-foreground"
                          >
                            <ReceiptText className="h-5 w-5" aria-hidden="true" />
                            {tReceipt("uploadButton")}
                          </Button>
                        ) : null}
                      </div>
                    </div>
                  </div>
                ) : null}
              </article>
            );
          })}
        </div>
      ) : (
        /* Sheet View (spreadsheet table with sticky left Player Name column) */
        <div className="space-y-2">
          <p className="text-base text-muted-foreground md:hidden">
            {t("swipeHint")}
          </p>
          <div className="overflow-x-auto rounded-2xl border border-border bg-card">
            <table className="min-w-full border-collapse text-left text-base">
              <thead>
                <tr className="border-b border-border bg-secondary/70">
                  <th
                    scope="col"
                    className="sticky left-0 z-20 min-w-[180px] border-r border-border bg-secondary px-4 py-3 font-bold text-foreground shadow-[2px_0_4px_-2px_rgba(0,0,0,0.08)]"
                  >
                    {t("colPlayerName")}
                  </th>
                  <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-foreground">
                    {t("colActivity")}
                  </th>
                  <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-foreground">
                    {t("colPlayFormat")}
                  </th>
                  <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-foreground">
                    {t("colGroup")}
                  </th>
                  <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-foreground">
                    {t("colAgeTier")}
                  </th>
                  <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-foreground">
                    {t("colCategory")}
                  </th>
                  <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-foreground">
                    {t("colPartnerTeam")}
                  </th>
                  <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-foreground">
                    {t("colVillage")}
                  </th>
                  <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-foreground">
                    {t("colStatus")}
                  </th>
                  {hasAnyPaidFee ? (
                    <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-foreground">
                      {t("colEntryFee")}
                    </th>
                  ) : null}
                  {isStaffView ? (
                    <>
                      <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-primary">
                        {t("colGender")}
                      </th>
                      <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-primary">
                        {t("colAge")}
                      </th>
                      <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-primary">
                        {t("colDob")}
                      </th>
                      <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-primary">
                        {t("colFatherSpouse")}
                      </th>
                      <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-primary">
                        {t("colPhone")}
                      </th>
                      <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-primary">
                        {t("colDistrict")}
                      </th>
                      <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-primary">
                        {t("colEmail")}
                      </th>
                      <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-primary">
                        {t("colNotes")}
                      </th>
                      <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-primary">
                        {t("colPaymentStatus")}
                      </th>
                      <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-primary">
                        {t("colFeeDue")}
                      </th>
                      <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-primary">
                        {t("colPaymentNote")}
                      </th>
                    </>
                  ) : null}
                  <th scope="col" className="whitespace-nowrap px-4 py-3 font-bold text-foreground">
                    {t("colAction")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {visibleRows.map((row) => {
                  const activityLabel = pickField(locale, row, "activity_name");
                  const categoryLabel = pickField(locale, row, "category_name");
                  const playerLabel = pickField(locale, row, "player_name");
                  const partnerLabel = pickField(locale, row, "partner_team");
                  const villageLabel = pickField(locale, row, "village_unit");
                  const hasMultiStaff =
                    isStaffView &&
                    Boolean(row.staff_members && row.staff_members.length > 1);
                  const staffExpanded = Boolean(expandedStaffRows[row.registration_id]);
                  const totalCols = (isStaffView ? 21 : 10) + (hasAnyPaidFee ? 1 : 0);

                  return (
                    <React.Fragment key={row.registration_id}>
                      <tr className="border-b border-border last:border-b-0 hover:bg-secondary/30">
                        <td className="sticky left-0 z-10 min-w-[180px] border-r border-border bg-card px-4 py-3 align-middle shadow-[2px_0_4px_-2px_rgba(0,0,0,0.06)]">
                          <div className="space-y-1">
                            <div className="flex flex-wrap items-center gap-1.5 font-semibold text-foreground">
                              <span>{playerLabel}</span>
                              {row.members.some((m) => m.is_current_user) ? (
                                <Badge variant="sports" className="text-base">
                                  {tClaim("youBadge")}
                                </Badge>
                              ) : row.members.some((m) => m.has_my_pending_claim) ? (
                                <Badge variant="preview" className="text-base">
                                  {tClaim("claimPendingBadge")}
                                </Badge>
                              ) : null}
                              {row.pending_edits_count > 0 ? (
                                <Badge variant="preview" className="text-base">
                                  {t("pendingReviewBadge")}
                                </Badge>
                              ) : null}
                            </div>
                            {hasMultiStaff ? (
                              <button
                                type="button"
                                aria-expanded={staffExpanded}
                                onClick={() => handleToggleStaffRow(row.registration_id)}
                                className="inline-flex min-h-12 items-center gap-1 text-base font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                              >
                                {staffExpanded ? (
                                  <ChevronUp className="h-4 w-4" aria-hidden="true" />
                                ) : (
                                  <ChevronDown className="h-4 w-4" aria-hidden="true" />
                                )}
                                {t("staffMembersToggle", {
                                  count: row.staff_members?.length ?? 0,
                                })}
                              </button>
                            ) : null}
                          </div>
                        </td>
                        <td className="whitespace-nowrap px-4 py-3 text-foreground">
                          {displayValue(activityLabel)}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3 text-foreground">
                          {displayValue(row.play_format)}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3 text-foreground">
                          {displayValue(row.group_label)}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3 text-foreground">
                          {displayValue(row.age_tier)}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3 text-foreground">
                          {displayValue(categoryLabel)}
                        </td>
                        <td className="px-4 py-3 text-foreground">
                          {row.needs_partner ? (
                            <Badge variant="preview" className="whitespace-nowrap text-sm">
                              {t("lookingForPartnerBadge")}
                            </Badge>
                          ) : (
                            displayValue(partnerLabel)
                          )}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3 text-foreground">
                          {displayValue(villageLabel)}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3">
                          <div className="flex flex-wrap items-center gap-1.5">
                            {row.status === "WITHDRAWN" ? (
                              <Badge variant="outline" className="text-base">
                                {tAdmin("withdrawnBadge")}
                              </Badge>
                            ) : row.status === "DISQUALIFIED" ? (
                              <Badge variant="outline" className="text-base">
                                {tAdmin("disqualifiedBadge")}
                              </Badge>
                            ) : null}
                            {row.is_locked_for_draw ? (
                              <Badge variant="secondary" className="text-base">
                                <Lock className="h-4 w-4" aria-hidden="true" />
                                {t("lockedBadge")}
                              </Badge>
                            ) : row.status !== "WITHDRAWN" &&
                              row.status !== "DISQUALIFIED" ? (
                              <Badge variant="sports" className="text-base">
                                {formatStatusLabel(row.status)}
                              </Badge>
                            ) : null}
                          </div>
                        </td>
                        {hasAnyPaidFee ? (
                          <td className="whitespace-nowrap px-4 py-3 text-foreground">
                            {formatFeeAmount(row.entry_fee_amount)}
                          </td>
                        ) : null}
                        {isStaffView ? (
                          <>
                            <td className="whitespace-nowrap px-4 py-3 text-foreground">
                              {displayValue(row.staff_fields?.gender)}
                            </td>
                            <td className="whitespace-nowrap px-4 py-3 text-foreground">
                              {displayValue(row.staff_fields?.age)}
                            </td>
                            <td className="whitespace-nowrap px-4 py-3 text-foreground">
                              {displayValue(row.staff_fields?.date_of_birth)}
                            </td>
                            <td className="whitespace-nowrap px-4 py-3 text-foreground">
                              {displayValue(row.staff_fields?.father_or_spouse_name)}
                            </td>
                            <td className="whitespace-nowrap px-4 py-3 text-foreground">
                              {displayValue(row.staff_fields?.phone)}
                            </td>
                            <td className="whitespace-nowrap px-4 py-3 text-foreground">
                              {displayValue(row.staff_fields?.district)}
                            </td>
                            <td className="whitespace-nowrap px-4 py-3 text-foreground">
                              {displayValue(row.staff_fields?.email)}
                            </td>
                            <td className="max-w-[220px] whitespace-pre-wrap break-words px-4 py-3 text-foreground">
                              {displayValue(row.staff_fields?.notes)}
                            </td>
                            <td className="whitespace-nowrap px-4 py-3 text-foreground">
                              {formatPaymentStatus(row.staff_fields?.payment_status)}
                            </td>
                            <td className="whitespace-nowrap px-4 py-3 text-foreground">
                              {row.staff_fields?.payment_status === "FREE"
                                ? t("freeBadge")
                                : t("feeAmountLabel", {
                                    amount: row.staff_fields?.fee_due ?? 0,
                                  })}
                            </td>
                            <td className="max-w-[220px] whitespace-pre-wrap break-words px-4 py-3 text-foreground">
                              {displayValue(row.staff_fields?.payment_note)}
                            </td>
                          </>
                        ) : null}
                        <td className="whitespace-nowrap px-4 py-3">
                          <div className="flex items-center gap-2">
                            {canDirectEdit ? (
                              <Button
                                type="button"
                                onClick={() => setDirectEditingRow(row)}
                                className="min-h-12 bg-primary text-base font-semibold text-primary-foreground shadow-sm hover:bg-primary/90"
                              >
                                <Pencil className="h-4 w-4" aria-hidden="true" />
                                {tAdmin("editButton")}
                              </Button>
                            ) : (
                              <Button
                                type="button"
                                variant={row.is_locked_for_draw ? "secondary" : "outline"}
                                disabled={row.is_locked_for_draw}
                                onClick={() => setEditingRow(row)}
                                className={cn(
                                  "min-h-12 text-base font-semibold",
                                  row.is_locked_for_draw
                                    ? "bg-secondary text-muted-foreground"
                                    : "border border-primary/50 bg-primary/15 text-primary hover:bg-primary hover:text-primary-foreground",
                                )}
                              >
                                {row.is_locked_for_draw ? (
                                  <>
                                    <Lock className="h-4 w-4" aria-hidden="true" />
                                    {t("lockedBadge")}
                                  </>
                                ) : (
                                  <>
                                    <PencilLine className="h-4 w-4" aria-hidden="true" />
                                    {t("suggestEdit")}
                                  </>
                                )}
                              </Button>
                            )}

                            {row.members.some(
                              (m) =>
                                m.is_unclaimed_guest && !m.has_my_pending_claim,
                            ) &&
                            !row.members.some((m) => m.is_current_user) &&
                            !isOfflineData ? (
                              <div className="flex items-center gap-1">
                                <Button
                                  type="button"
                                  variant="outline"
                                  onClick={() => setClaimingRow(row)}
                                  className="min-h-12 text-base"
                                >
                                  <UserCheck className="h-4 w-4" aria-hidden="true" />
                                  {tClaim("itsMeButton")}
                                </Button>
                                <InfoTip
                                  label={tClaim("infoLabel")}
                                  title={tClaim("infoTitle")}
                                >
                                  <p>{tClaim("infoBody")}</p>
                                </InfoTip>
                              </div>
                            ) : null}

                            {(row.status === "REGISTERED" ||
                              row.status === "CHECKED_IN") &&
                            !isOfflineData &&
                        asksForPhotos ? (
                              <Button
                                type="button"
                                variant="outline"
                                onClick={() => {
                                  setReceiptRow(row);
                                  setReceiptSheetOpen(true);
                                }}
                                className="min-h-12 text-base"
                              >
                                <ReceiptText className="h-4 w-4" aria-hidden="true" />
                                {tReceipt("uploadButton")}
                              </Button>
                            ) : null}
                          </div>
                        </td>
                      </tr>

                      {hasMultiStaff && staffExpanded && row.staff_members ? (
                        <tr className="border-b border-border bg-secondary/30">
                          <td colSpan={totalCols} className="p-4">
                            <div className="space-y-2">
                              <p className="text-base font-bold text-primary">
                                {t("staffMembersHeading")}
                              </p>
                              <div className="grid gap-3 md:grid-cols-2">
                                {row.staff_members.map((member, memberIdx) => {
                                  const memberName = pickField(locale, member, "display_name");
                                  const memberVillage = pickField(locale, member, "village_unit");
                                  return (
                                    <div
                                      key={member.member_id ?? `guest-${memberIdx}`}
                                      className="rounded-xl border border-border bg-card p-3 text-base"
                                    >
                                      <p className="font-semibold text-foreground">
                                        {memberName}
                                        {memberVillage ? ` · ${memberVillage}` : ""}
                                      </p>
                                    <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-base">
                                      <dt className="text-muted-foreground">{t("colGender")}</dt>
                                      <dd className="text-foreground">{displayValue(member.gender)}</dd>
                                      <dt className="text-muted-foreground">{t("colAge")}</dt>
                                      <dd className="text-foreground">{displayValue(member.age)}</dd>
                                      <dt className="text-muted-foreground">{t("colDob")}</dt>
                                      <dd className="text-foreground">{displayValue(member.date_of_birth)}</dd>
                                      <dt className="text-muted-foreground">{t("colFatherSpouse")}</dt>
                                      <dd className="break-words text-foreground">{displayValue(member.father_or_spouse_name)}</dd>
                                      <dt className="text-muted-foreground">{t("colPhone")}</dt>
                                      <dd className="break-words text-foreground">{displayValue(member.phone)}</dd>
                                      <dt className="text-muted-foreground">{t("colDistrict")}</dt>
                                      <dd className="break-words text-foreground">{displayValue(member.district)}</dd>
                                      <dt className="text-muted-foreground">{t("colEmail")}</dt>
                                      <dd className="break-words text-foreground">{displayValue(member.email)}</dd>
                                      <dt className="text-muted-foreground">{t("colPaymentStatus")}</dt>
                                      <dd className="break-words text-foreground">{formatPaymentStatus(member.payment_status)}</dd>
                                      <dt className="text-muted-foreground">{t("colFeeDue")}</dt>
                                      <dd className="break-words text-foreground">
                                        {member.payment_status === "FREE"
                                          ? t("freeBadge")
                                          : t("feeAmountLabel", {
                                              amount: member.fee_due ?? 0,
                                            })}
                                      </dd>
                                      <dt className="text-muted-foreground">{t("colPaymentNote")}</dt>
                                      <dd className="whitespace-pre-wrap break-words text-foreground">{displayValue(member.payment_note)}</dd>
                                    </dl>
                                  </div>
                                  );
                                })}
                              </div>
                            </div>
                          </td>
                        </tr>
                      ) : null}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Progressive pagination */}
      {filteredRows.length > visibleCount ? (
        <div className="flex justify-center pt-2">
          <Button
            type="button"
            variant="outline"
            onClick={() => setVisibleCount((prev) => prev + PAGE_SIZE)}
            className="min-h-12 px-6 text-base"
          >
            {t("showMore", {
              shown: visibleRows.length,
              total: filteredRows.length,
              remaining: filteredRows.length - visibleRows.length,
            })}
          </Button>
        </div>
      ) : null}

      <SuggestEditSheet
        open={Boolean(editingRow)}
        onClose={() => setEditingRow(null)}
        festivalSlug={festivalSlug}
        row={editingRow}
        activities={data.filters.activities}
        categories={data.filters.categories}
        availablePartnerPeers={availablePartnerPeers}
        isSignedIn={isSignedIn}
        onSubmitted={handleSuggestionSubmitted}
      />

      <IdentityClaimSheet
        open={Boolean(claimingRow)}
        onClose={() => setClaimingRow(null)}
        festivalSlug={festivalSlug}
        row={claimingRow}
        isSignedIn={isSignedIn}
        onSubmitted={handleClaimSubmitted}
      />

      <PaymentReceiptSheet
        open={receiptSheetOpen}
        onClose={() => setReceiptSheetOpen(false)}
        festivalSlug={festivalSlug}
        initialRow={receiptRow}
        availableRows={data.rows}
        isSignedIn={isSignedIn}
        festivalBillingBasis={data.festival.fee_billing_basis}
        feeInstructions={data.festival.fee_instructions}
        feeInstructionsHi={data.festival.fee_instructions_hi}
        ownStatuses={ownPaymentStatuses}
        onSubmitted={() => {
          void loadMyStatus();
          if (isStaffView) void loadSheet();
        }}
      />

      {canDirectEdit ? (
        <AdminDirectEditSheet
          open={Boolean(directEditingRow)}
          onClose={() => setDirectEditingRow(null)}
          festivalSlug={festivalSlug}
          row={directEditingRow}
          activities={data.filters.activities}
          categories={data.filters.categories}
          availablePartnerPeers={availablePartnerPeers}
          onSaved={() => {
            void loadSheet();
            void loadMyStatus();
          }}
        />
      ) : null}
    </div>
  );
}
