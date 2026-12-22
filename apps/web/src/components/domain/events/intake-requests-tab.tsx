"use client";

import { apiFetch, type AdminMemberProfile } from "@moc-community/api-client";
import {
  AlertTriangle,
  Check,
  Clock,
  GitMerge,
  RefreshCw,
  Search,
  Undo2,
  X,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import { EditSuggestionsPanel } from "@/components/domain/events/edit-suggestions-panel";
import { IdentityClaimsPanel } from "@/components/domain/events/identity-claims-panel";
import { PaymentReceiptsPanel } from "@/components/domain/events/payment-receipts-panel";
import { TalentNominationsPanel } from "@/components/domain/events/talent-nominations-panel";
import { useSync } from "@/components/domain/sync-provider";
import { Link } from "@/i18n/routing";
import { fetchCategoryDetail } from "@/lib/events/api";
import { readableIntakeAnswers, type IntakePromptLike } from "@/lib/events/intake";
import {
  applyCorrectionRequest,
  approveRequest,
  fetchFestivalRequests,
  fetchIntakeOptions,
  mergeRequest,
  rejectRequest,
  undoAutoAddedRequest,
  type FestivalRequestsResponse,
  type IntakeRequestItem,
  type IntakeStaffRequest,
  type PlayerLinks,
} from "@/lib/events/intake-api";
import { localDb, type LocalRegistrationRequestRecord } from "@/lib/offline/db";
import { enqueueRequestAction } from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";

type StatusFilter = "WAITING" | "AUTO_ADDED" | "APPROVED" | "MERGED" | "REJECTED" | "UNDONE";
type TypeFilter = "ALL" | "NEW" | "ADD_EVENTS" | "CORRECTION";

type MemberMatchRow = {
  id: string;
  full_name: string;
  father_or_spouse_name?: string;
  village_unit?: string;
  district?: string;
  phone?: string;
  date_of_birth?: string | null;
  approx_age?: number | null;
  gender?: string;
  signed_in?: boolean;
  match_reasons?: string[];
  existing_category_ids?: string[];
};

type ExistingRegItem = {
  id: string;
  categoryLabel: string;
  displayName: string;
};

const MERGE_FIELDS = [
  "full_name",
  "father_or_spouse_name",
  "village_unit",
  "district",
  "phone",
  "date_of_birth",
  "approx_age",
  "gender",
] as const;

function asItems(raw: unknown): IntakeRequestItem[] {
  return Array.isArray(raw) ? (raw as IntakeRequestItem[]) : [];
}

type IntakeItemWithExtras = IntakeRequestItem & {
  custom_responses?: Record<string, string>;
  rules_declaration_accepted?: boolean;
  rules_declaration_accepted_at?: string | null;
};

function asWarnings(raw: unknown): Array<Record<string, unknown>> {
  return Array.isArray(raw) ? (raw as Array<Record<string, unknown>>) : [];
}

interface CapLimitDetail {
  bucket: string;
  current: number | null;
  combined: number | null;
  limit: number | null;
}

function getCapWarning(warnings: Array<Record<string, unknown>>): CapLimitDetail | null {
  const found = warnings.find((w) => String(w.code) === "entry_limit_exceeded");
  if (!found) return null;
  return {
    bucket: String(found.bucket ?? "sports").toLowerCase(),
    current: found.current == null ? null : Number(found.current),
    combined: found.combined == null ? null : Number(found.combined),
    limit: found.limit == null ? null : Number(found.limit),
  };
}

function parseCapErrorBody(errorBody: Record<string, unknown> | null | undefined): CapLimitDetail {
  return {
    bucket: String(errorBody?.bucket ?? "sports").toLowerCase(),
    current: errorBody?.current == null ? null : Number(errorBody.current),
    combined: errorBody?.combined == null ? null : Number(errorBody.combined),
    limit: errorBody?.limit == null ? null : Number(errorBody.limit),
  };
}

function asMemberMatch(raw: Record<string, unknown>): MemberMatchRow {
  return {
    id: String(raw.id ?? ""),
    full_name: String(raw.full_name ?? ""),
    father_or_spouse_name: raw.father_or_spouse_name ? String(raw.father_or_spouse_name) : "",
    village_unit: raw.village_unit ? String(raw.village_unit) : "",
    district: raw.district ? String(raw.district) : "",
    phone: raw.phone ? String(raw.phone) : "",
    date_of_birth: raw.date_of_birth ? String(raw.date_of_birth) : null,
    approx_age: typeof raw.approx_age === "number" ? raw.approx_age : null,
    gender: raw.gender ? String(raw.gender) : "",
    signed_in: Boolean(raw.signed_in),
    match_reasons: Array.isArray(raw.match_reasons)
      ? raw.match_reasons.map((r) => String(r))
      : [],
    existing_category_ids: Array.isArray(raw.existing_category_ids)
      ? raw.existing_category_ids.map((id) => String(id))
      : [],
  };
}

function formatDateTime(iso: string | null | undefined, locale: string): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(locale === "hi" ? "hi-IN" : "en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

type MergeFieldSource = {
  full_name?: string | null;
  father_or_spouse_name?: string | null;
  village_unit?: string | null;
  district?: string | null;
  phone?: string | null;
  phone_raw?: string | null;
  date_of_birth?: string | null;
  approx_age?: number | null;
  gender?: string | null;
};

function fieldValue(obj: MergeFieldSource, field: (typeof MERGE_FIELDS)[number]): string {
  switch (field) {
    case "phone": {
      const p = String(obj.phone ?? "").trim();
      const raw = String(obj.phone_raw ?? "").trim();
      return p || raw;
    }
    case "full_name":
      return String(obj.full_name ?? "").trim();
    case "father_or_spouse_name":
      return String(obj.father_or_spouse_name ?? "").trim();
    case "village_unit":
      return String(obj.village_unit ?? "").trim();
    case "district":
      return String(obj.district ?? "").trim();
    case "date_of_birth":
      return String(obj.date_of_birth ?? "").trim();
    case "approx_age":
      return obj.approx_age == null ? "" : String(obj.approx_age).trim();
    case "gender":
      return String(obj.gender ?? "").trim();
  }
}

function isPhoneInvalidKeepSaved(req: IntakeStaffRequest, member: MemberMatchRow): boolean {
  return (
    !String(req.phone ?? "").trim() &&
    Boolean(String(req.phone_raw ?? "").trim()) &&
    Boolean(String(member.phone ?? "").trim())
  );
}

function toStringArray(raw: unknown): string[] {
  return Array.isArray(raw) ? raw.map((x) => String(x)) : [];
}

function toLocalRequest(
  r: IntakeStaffRequest,
  syncPending: boolean,
  syncError?: string,
): LocalRegistrationRequestRecord {
  return {
    id: r.id,
    festival_id: r.festival_id,
    reference_code: r.reference_code,
    request_type: r.request_type,
    status: r.status,
    full_name: r.full_name,
    father_or_spouse_name: r.father_or_spouse_name,
    gender: r.gender,
    date_of_birth: r.date_of_birth,
    approx_age: r.approx_age,
    village_unit: r.village_unit,
    district: r.district,
    phone: r.phone,
    phone_raw: r.phone_raw,
    is_on_behalf: r.is_on_behalf,
    submitted_by_name: r.submitted_by_name,
    submitted_by_phone: r.submitted_by_phone,
    submitted_by_phone_raw: r.submitted_by_phone_raw,
    items: asItems(r.items),
    is_late: r.is_late,
    team_player_matches: r.team_player_matches,
    correction_note: r.correction_note,
    warnings: asWarnings(r.warnings),
    matched_member_id: r.matched_member_id,
    matched_member_summary: r.matched_member_summary,
    candidate_matches: r.candidate_matches,
    created_registration_ids: toStringArray(r.created_registration_ids),
    reviewed_by_name: r.reviewed_by_name,
    reviewed_at: r.reviewed_at,
    review_note: r.review_note,
    sync_pending: syncPending,
    sync_error: syncError,
    version: r.version,
    created_at: r.created_at,
    updated_at: r.updated_at,
  };
}

function toStaffRequest(r: LocalRegistrationRequestRecord): IntakeStaffRequest {
  return {
    id: r.id,
    festival_id: r.festival_id,
    reference_code: r.reference_code,
    request_type: r.request_type,
    status: r.status,
    full_name: r.full_name,
    father_or_spouse_name: r.father_or_spouse_name ?? "",
    gender: r.gender ?? "",
    date_of_birth: r.date_of_birth ?? null,
    approx_age: r.approx_age ?? null,
    village_unit: r.village_unit ?? "",
    district: r.district ?? "",
    phone: r.phone ?? "",
    phone_raw: r.phone_raw ?? "",
    is_on_behalf: Boolean(r.is_on_behalf),
    submitted_by_name: r.submitted_by_name ?? "",
    submitted_by_phone: r.submitted_by_phone ?? "",
    submitted_by_phone_raw: r.submitted_by_phone_raw ?? "",
    items: r.items.map((item) => {
      const extra = item as IntakeItemWithExtras;
      return {
        category_id: item.category_id ?? "",
        module_label: item.module_label ?? "",
        module_label_hi: item.module_label_hi ?? "",
        category_label: item.category_label ?? "",
        category_label_hi: item.category_label_hi ?? "",
        partner_mode: item.partner_mode ?? "NONE",
        partner_name: item.partner_name ?? "",
        partner_phone: item.partner_phone ?? "",
        partner_phone_raw: item.partner_phone_raw ?? "",
        team_mode: item.team_mode ?? "NONE",
        team_name: item.team_name ?? "",
        team_players: item.team_players ?? [],
        performance_title: item.performance_title ?? "",
        custom_responses: extra.custom_responses ?? {},
        rules_declaration_accepted: Boolean(extra.rules_declaration_accepted),
        rules_declaration_accepted_at: extra.rules_declaration_accepted_at ?? null,
        warnings: item.warnings,
      };
    }),
    is_late: Boolean(r.is_late),
    team_player_matches: (r.team_player_matches ??
      []) as unknown as IntakeStaffRequest["team_player_matches"],
    correction_note: r.correction_note ?? "",
    warnings: r.warnings ?? [],
    matched_member_id: r.matched_member_id ?? null,
    matched_member_summary: r.matched_member_summary ?? null,
    candidate_matches: r.candidate_matches ?? [],
    created_registration_ids: r.created_registration_ids ?? [],
    reviewed_by_name: r.reviewed_by_name ?? "",
    reviewed_at: r.reviewed_at ?? null,
    review_note: r.review_note ?? "",
    version: r.version ?? 0,
    created_at: r.created_at ?? "",
    updated_at: r.updated_at ?? "",
  };
}

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/** An ordinary case is approved with one tap; these need a choice first. */
function needsChoices(req: IntakeStaffRequest): boolean {
  return (
    req.request_type !== "NEW" ||
    (req.team_player_matches ?? []).length > 0 ||
    asItems(req.items).some((i) => i.partner_mode === "NAMED") ||
    getCapWarning(asWarnings(req.warnings)) !== null
  );
}

export function IntakeRequestsTab({
  festivalId,
  slug,
  onChanged,
  canOverrideCap = false,
  pendingEditsCount = 0,
  pendingClaimsCount = 0,
  pendingReceiptsCount = 0,
  pendingNominationsCount = 0,
  onEditCountsChange,
  onClaimCountsChange,
  onReceiptCountsChange,
  onNominationCountsChange,
  onRefreshEditsCount,
  onRefreshExtraCounts,
  receiptsRefreshKey,
  onReceiptMutated,
}: {
  festivalId: string;
  slug: string;
  onChanged?: (counts: FestivalRequestsResponse["counts"]) => void;
  canOverrideCap?: boolean;
  pendingEditsCount?: number;
  pendingClaimsCount?: number;
  pendingReceiptsCount?: number;
  pendingNominationsCount?: number;
  onEditCountsChange?: (counts: { pending: number; approved: number; rejected: number }) => void;
  onClaimCountsChange?: (counts: { pending: number; approved: number; rejected: number }) => void;
  onReceiptCountsChange?: (counts: { pending: number; verified: number; rejected: number }) => void;
  onNominationCountsChange?: (counts: {
    pending: number;
    shortlisted: number;
    approved: number;
    rejected: number;
    published: number;
  }) => void;
  onRefreshEditsCount?: () => void | Promise<void>;
  onRefreshExtraCounts?: () => void | Promise<void>;
  receiptsRefreshKey?: number;
  onReceiptMutated?: () => void;
}) {
  const t = useTranslations("requests");
  const tEdits = useTranslations("editSuggestionsInbox");
  const tNom = useTranslations("nominationsInbox");
  const tPrint = useTranslations("participantPrint");
  const tWork = useTranslations("work");
  const locale = useLocale();
  const { isOnline, refreshLocalState } = useSync();

  const [inboxSection, setInboxSection] = useState<
    "intake" | "edits" | "claims" | "receipts" | "nominations"
  >("intake");
  const [editPendingCount, setEditPendingCount] = useState<number>(pendingEditsCount);
  const [claimPendingCount, setClaimPendingCount] = useState<number>(pendingClaimsCount);
  const [receiptPendingCount, setReceiptPendingCount] = useState<number>(pendingReceiptsCount);
  const [nominationPendingCount, setNominationPendingCount] =
    useState<number>(pendingNominationsCount);

  useEffect(() => {
    setEditPendingCount(pendingEditsCount);
  }, [pendingEditsCount]);

  useEffect(() => {
    setClaimPendingCount(pendingClaimsCount);
  }, [pendingClaimsCount]);

  useEffect(() => {
    setReceiptPendingCount(pendingReceiptsCount);
  }, [pendingReceiptsCount]);

  useEffect(() => {
    setNominationPendingCount(pendingNominationsCount);
  }, [pendingNominationsCount]);

  const handleEditCountsChange = useCallback(
    (next: { pending: number; approved: number; rejected: number }) => {
      setEditPendingCount(next.pending);
      onEditCountsChange?.(next);
    },
    [onEditCountsChange],
  );

  const handleClaimCountsChange = useCallback(
    (next: { pending: number; approved: number; rejected: number }) => {
      setClaimPendingCount(next.pending);
      onClaimCountsChange?.(next);
    },
    [onClaimCountsChange],
  );

  const handleReceiptCountsChange = useCallback(
    (next: { pending: number; verified: number; rejected: number }) => {
      setReceiptPendingCount(next.pending);
      onReceiptCountsChange?.(next);
    },
    [onReceiptCountsChange],
  );

  const handleNominationCountsChange = useCallback(
    (next: {
      pending: number;
      shortlisted: number;
      approved: number;
      rejected: number;
      published: number;
    }) => {
      setNominationPendingCount(next.pending);
      onNominationCountsChange?.(next);
    },
    [onNominationCountsChange],
  );

  const [statusFilter, setStatusFilter] = useState<StatusFilter>("WAITING");
  const [typeFilter, setTypeFilter] = useState<TypeFilter>("ALL");
  const [search, setSearch] = useState("");
  const [counts, setCounts] = useState<FestivalRequestsResponse["counts"]>({
    waiting: 0,
    auto_added: 0,
    approved: 0,
    merged: 0,
    rejected: 0,
    undone: 0,
  });
  const [rows, setRows] = useState<IntakeStaffRequest[]>([]);
  const [catLabels, setCatLabels] = useState<Record<string, string>>({});
  const [allCatIds, setAllCatIds] = useState<string[]>([]);
  const [catPrompts, setCatPrompts] = useState<Record<string, IntakePromptLike[]>>({});
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Merge / correction modal state
  const [mergeTarget, setMergeTarget] = useState<{
    req: IntakeStaffRequest;
    member: MemberMatchRow;
    mode: "merge" | "correction";
  } | null>(null);
  const [fieldChoices, setFieldChoices] = useState<Record<string, "existing" | "incoming">>({});
  const [mergeAddItems, setMergeAddItems] = useState(true);
  const [mergeAddCatIds, setMergeAddCatIds] = useState<string[]>([]);
  const [mergeRemoveRegIds, setMergeRemoveRegIds] = useState<string[]>([]);
  const [existingRegs, setExistingRegs] = useState<ExistingRegItem[]>([]);
  const [loadingRegs, setLoadingRegs] = useState(false);
  const [mergeNote, setMergeNote] = useState("");
  const [mergeOverrideCap, setMergeOverrideCap] = useState(false);

  // Approve options panel state per request ID
  const [approvePanelId, setApprovePanelId] = useState<string | null>(null);
  const [approveCatIds, setApproveCatIds] = useState<string[]>([]);
  const [approvePartnerLinks, setApprovePartnerLinks] = useState<Record<string, string>>({});
  const [approvePlayerLinks, setApprovePlayerLinks] = useState<PlayerLinks>({});
  const [approveNote, setApproveNote] = useState("");
  const [approveAllowNonNew, setApproveAllowNonNew] = useState(false);
  const [approveOverrideCap, setApproveOverrideCap] = useState(false);
  const [capConflictByReq, setCapConflictByReq] = useState<Record<string, CapLimitDetail>>({});
  const [partnerChoices, setPartnerChoices] = useState<MemberMatchRow[]>([]);

  // Manual member search picker (works when candidate_matches is empty or for AUTO_ADDED)
  const [manualPickerReqId, setManualPickerReqId] = useState<string | null>(null);
  const [manualQuery, setManualQuery] = useState("");
  const [manualResults, setManualResults] = useState<MemberMatchRow[]>([]);
  const [manualSearching, setManualSearching] = useState(false);

  // Modals
  const [rejectTarget, setRejectTarget] = useState<IntakeStaffRequest | null>(null);
  const [rejectNote, setRejectNote] = useState("");
  const [undoTarget, setUndoTarget] = useState<IntakeStaffRequest | null>(null);
  const [lockedModalOpen, setLockedModalOpen] = useState(false);
  /** Adds the person although the draw is made; staff then place them in it by hand (FR-029). */
  const [addAfterDraw, setAddAfterDraw] = useState<(() => void) | null>(null);
  const [pendingLocalIds, setPendingLocalIds] = useState<Set<string>>(new Set());
  const [localSyncErrors, setLocalSyncErrors] = useState<Map<string, string>>(new Map());
  // Set when an action would remove an entry that has a payment: staff say yes first.
  const [paymentGuard, setPaymentGuard] = useState<{
    name: string;
    confirm: () => void;
  } | null>(null);
  const activeModalRef = useRef<HTMLDivElement | null>(null);
  // Opens on top of the undo or merge dialog, which keeps `activeModalRef`.
  const paymentModalRef = useRef<HTMLDivElement | null>(null);
  const activeModalKey = lockedModalOpen
    ? "locked"
    : paymentGuard
      ? "payment"
    : mergeTarget
      ? "merge"
      : rejectTarget
        ? "reject"
        : undoTarget
          ? "undo"
          : null;

  // Close open dialogs on Escape key
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      if (lockedModalOpen) setLockedModalOpen(false);
      else if (paymentGuard) setPaymentGuard(null);
      else if (mergeTarget) setMergeTarget(null);
      else if (rejectTarget) setRejectTarget(null);
      else if (undoTarget) setUndoTarget(null);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [lockedModalOpen, paymentGuard, mergeTarget, rejectTarget, undoTarget]);

  // Initial focus, Tab focus trap, and focus restoration for custom dialogs
  useEffect(() => {
    if (!activeModalKey) return;
    const modalRef = activeModalKey === "payment" ? paymentModalRef : activeModalRef;
    const prevFocused =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const raf = window.requestAnimationFrame(() => {
      const target = modalRef.current;
      if (!target) return;
      const focusables = Array.from(
        target.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR),
      );
      if (focusables.length > 0) focusables[0].focus();
      else target.focus();
    });
    const onTrap = (e: KeyboardEvent) => {
      if (e.key !== "Tab") return;
      const target = modalRef.current;
      if (!target) return;
      const focusables = Array.from(
        target.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR),
      );
      if (focusables.length === 0) {
        e.preventDefault();
        return;
      }
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey) {
        if (document.activeElement === first || !target.contains(document.activeElement)) {
          e.preventDefault();
          last.focus();
        }
      } else if (document.activeElement === last || !target.contains(document.activeElement)) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onTrap);
    return () => {
      window.cancelAnimationFrame(raf);
      document.removeEventListener("keydown", onTrap);
      if (prevFocused && prevFocused.isConnected) prevFocused.focus();
    };
  }, [activeModalKey]);

  // Load category label lookup & category IDs for correction removal checks
  useEffect(() => {
    if (!isOnline) return;
    fetchIntakeOptions(slug)
      .then((res) => {
        if (!res.ok || !res.data) return;
        const map: Record<string, string> = {};
        const ids: string[] = [];
        const prompts: Record<string, IntakePromptLike[]> = {};
        for (const mod of res.data.modules) {
          const modLabel = pickField(locale, mod, "name");
          for (const cat of mod.categories) {
            prompts[cat.id] = mod.intake_prompts ?? [];
            map[cat.id] = `${modLabel} — ${pickField(locale, cat, "name")}`;
            ids.push(cat.id);
          }
        }
        setCatLabels(map);
        setAllCatIds(ids);
        setCatPrompts(prompts);
      })
      .catch(() => {});
  }, [slug, locale, isOnline]);

  const formatConflictError = useCallback(
    (status: number, errCode: string | null, errorBody?: Record<string, unknown> | null) => {
      if (
        errCode === "partner_not_found" ||
        errCode === "registration_not_found" ||
        errCode === "already_entered"
      ) {
        return t(`error.${errCode}`);
      }
      if (status === 409) {
        if (errCode === "bracket_locked") {
          setLockedModalOpen(true);
          return t("error.bracketLocked");
        }
        if (errCode === "entry_limit_exceeded") {
          const cap = parseCapErrorBody(errorBody);
          if (cap.current != null && cap.combined != null && cap.limit != null) {
            return t("error.entryLimitExceeded", {
              bucket: cap.bucket === "cultural" ? t("bucketCultural") : t("bucketSports"),
              current: cap.current,
              combined: cap.combined,
              limit: cap.limit,
            });
          }
          return t("error.entryLimitExceededShort");
        }
        const by = errorBody?.reviewed_by_name ? String(errorBody.reviewed_by_name) : "";
        const at = errorBody?.reviewed_at
          ? formatDateTime(String(errorBody.reviewed_at), locale)
          : "";
        const curStatus = errorBody?.current_status ? String(errorBody.current_status) : "";
        if (by || at || curStatus) {
          const statusLabel =
            curStatus && t.has(`status.${curStatus}`) ? t(`status.${curStatus}`) : curStatus;
          return t("error.alreadyReviewedDetail", {
            name: by || "—",
            time: at || "—",
            status: statusLabel || "—",
          });
        }
        return t("error.alreadyReviewed");
      }
      if (errCode === "use_merge_or_correction") return t("error.useMergeOrCorrection");
      return t("error.failed");
    },
    [t, locale],
  );

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    const outboxItems = await localDb.sync_outbox
      .where("status")
      .anyOf("QUEUED", "RETRYING", "REJECTED")
      .toArray()
      .catch(() => []);
    const localPending = new Set(
      outboxItems
        .filter(
          (i) =>
            i.entity_type === "RegistrationRequest" &&
            (i.status === "QUEUED" || i.status === "RETRYING"),
        )
        .map((i) => i.entity_id),
    );
    const localErrors = new Map<string, string>();
    for (const item of outboxItems) {
      if (item.entity_type === "RegistrationRequest" && item.status === "REJECTED") {
        localErrors.set(item.entity_id, item.error_message || "Rejected");
      }
    }
    const existingLocalRows = await localDb.registration_requests
      .where("festival_id")
      .equals(festivalId)
      .toArray()
      .catch(() => []);
    for (const lr of existingLocalRows) {
      if (lr.sync_error && !localErrors.has(lr.id)) {
        localErrors.set(lr.id, lr.sync_error);
      }
    }
    setPendingLocalIds(localPending);
    setLocalSyncErrors(localErrors);

    if (isOnline) {
      const res = await fetchFestivalRequests(slug, {
        status: statusFilter,
        type: typeFilter === "ALL" ? undefined : typeFilter,
        q: search.trim() || undefined,
      }).catch(() => null);
      if (res && res.status === 403) {
        setRows([]);
        setError(tWork("accessDeniedBody"));
        setLoading(false);
        return;
      }
      if (res && res.ok && res.data) {
        setCounts(res.data.counts);
        setRows(res.data.results);
        onChanged?.(res.data.counts);
        void localDb.registration_requests
          .bulkPut(
            res.data.results.map((r) =>
              toLocalRequest(r, localPending.has(r.id), localErrors.get(r.id)),
            ),
          )
          .catch(() => {});
        setLoading(false);
        return;
      }
    }

    // Offline cache fallback (preserves cached candidate_matches & matched_member_summary)
    const cached = existingLocalRows;
    const c = { waiting: 0, auto_added: 0, approved: 0, merged: 0, rejected: 0, undone: 0 };
    for (const r of cached) {
      if (r.status === "WAITING") c.waiting += 1;
      else if (r.status === "AUTO_ADDED") c.auto_added += 1;
      else if (r.status === "APPROVED") c.approved += 1;
      else if (r.status === "MERGED") c.merged += 1;
      else if (r.status === "REJECTED") c.rejected += 1;
      else if (r.status === "UNDONE") c.undone += 1;
    }
    setCounts(c);
    onChanged?.(c);
    const q = search.trim().toLowerCase();
    const digits = q.replace(/\D/g, "");
    setRows(
      cached
        .filter((r) => r.status === statusFilter)
        .filter((r) => typeFilter === "ALL" || r.request_type === typeFilter)
        .filter((r) => {
          if (!q) return true;
          const hay = [
            r.full_name,
            r.reference_code,
            r.village_unit,
            r.father_or_spouse_name,
            r.district,
            r.phone,
            r.phone_raw,
          ]
            .filter(Boolean)
            .join(" ")
            .toLowerCase();
          if (hay.includes(q)) return true;
          if (digits.length >= 3) {
            const pDigits = `${r.phone ?? ""} ${r.phone_raw ?? ""}`.replace(/\D/g, "");
            if (pDigits.includes(digits)) return true;
          }
          return false;
        })
        // Waiting cases oldest first, like the server; the rest newest first.
        .sort(
          (a, b) =>
            (a.created_at ?? "").localeCompare(b.created_at ?? "") *
            (statusFilter === "WAITING" ? 1 : -1),
        )
        .map(toStaffRequest),
    );
    setLoading(false);
  }, [festivalId, slug, statusFilter, typeFilter, search, isOnline, onChanged, tWork]);

  useEffect(() => {
    void load();
  }, [load]);

  const searchManualMembers = async (query: string) => {
    const clean = query.trim();
    if (!clean) {
      setManualResults([]);
      return;
    }
    setManualSearching(true);
    try {
      if (isOnline) {
        const res = await apiFetch<AdminMemberProfile[]>(
          `/api/v1/admin/members/?q=${encodeURIComponent(clean)}`,
        );
        if (res.ok && res.data) {
          setManualResults(
            res.data.slice(0, 10).map((m) => ({
              id: m.id,
              full_name: m.full_name,
              father_or_spouse_name: m.father_or_spouse_name ?? "",
              village_unit: m.village_unit ?? "",
              district: m.district ?? "",
              phone: m.phone ?? "",
              date_of_birth: m.date_of_birth ?? null,
              approx_age: m.approx_age ?? null,
              gender: m.gender ?? "",
              signed_in: Boolean(m.signed_in),
            })),
          );
          setManualSearching(false);
          return;
        }
      }
      const lower = clean.toLowerCase();
      const all = await localDb.members.toArray().catch(() => []);
      setManualResults(
        all
          .filter(
            (m) =>
              m.full_name.toLowerCase().includes(lower) ||
              (m.phone ?? "").includes(clean) ||
              (m.village_unit ?? "").toLowerCase().includes(lower),
          )
          .slice(0, 10)
          .map((m) => ({
            id: m.id,
            full_name: m.full_name,
            father_or_spouse_name: m.father_or_spouse_name ?? "",
            village_unit: m.village_unit ?? "",
            district: m.district ?? "",
            phone: m.phone ?? "",
            date_of_birth: m.date_of_birth ?? null,
            approx_age: m.approx_age ?? null,
            gender: m.gender ?? "",
          })),
      );
    } finally {
      setManualSearching(false);
    }
  };

  const openApprovePanel = (req: IntakeStaffRequest) => {
    const items = asItems(req.items);
    if (approvePanelId === req.id) {
      setApprovePanelId(null);
      return;
    }
    setApprovePanelId(req.id);
    setApproveCatIds(items.map((i) => i.category_id).filter((id): id is string => Boolean(id)));
    setApprovePartnerLinks({});
    setApprovePlayerLinks({});
    setApproveNote("");
    setApproveAllowNonNew(req.request_type !== "NEW");
    setApproveOverrideCap(false);
    if (partnerChoices.length === 0 && items.some((i) => i.partner_mode === "NAMED")) {
      if (isOnline) {
        void apiFetch<AdminMemberProfile[]>("/api/v1/admin/members/")
          .then((res) => {
            if (res.ok && res.data) {
              setPartnerChoices(
                res.data.map((m) => ({
                  id: m.id,
                  full_name: m.full_name,
                  village_unit: m.village_unit ?? "",
                  father_or_spouse_name: m.father_or_spouse_name ?? "",
                })),
              );
            }
          })
          .catch(() => {});
      } else {
        void localDb.members
          .toArray()
          .then((all) =>
            setPartnerChoices(
              all.map((m) => ({
                id: m.id,
                full_name: m.full_name,
                village_unit: m.village_unit ?? "",
                father_or_spouse_name: m.father_or_spouse_name ?? "",
              })),
            ),
          )
          .catch(() => {});
      }
    }
  };

  const openMerge = async (
    req: IntakeStaffRequest,
    member: MemberMatchRow,
    mode: "merge" | "correction",
  ) => {
    const initial: Record<string, "existing" | "incoming"> = {};
    for (const f of MERGE_FIELDS) {
      if (f === "phone" && isPhoneInvalidKeepSaved(req, member)) {
        initial.phone = "existing";
        continue;
      }
      const ex = fieldValue(member, f);
      const inc = fieldValue(req, f);
      if (inc && !ex) initial[f] = "incoming";
      else if (ex && !inc) initial[f] = "existing";
      // Leave differing non-empty fields UNSET until staff explicitly chooses.
    }
    const items = asItems(req.items);
    setFieldChoices(initial);
    setMergeAddItems(true);
    setMergeAddCatIds(items.map((i) => i.category_id).filter((id): id is string => Boolean(id)));
    setMergeRemoveRegIds([]);
    setMergeNote("");
    setMergeOverrideCap(false);
    setError(null);
    setExistingRegs([]);
    setMergeTarget({ req, member, mode });

    if (mode === "correction" && isOnline) {
      setLoadingRegs(true);
      let labelMap = catLabels;
      let targetCatIds = member.existing_category_ids?.length
        ? member.existing_category_ids
        : allCatIds;
      if (!targetCatIds.length) {
        const optRes = await fetchIntakeOptions(slug).catch(() => null);
        if (optRes?.ok && optRes.data) {
          const freshMap: Record<string, string> = { ...catLabels };
          const ids: string[] = [];
          for (const mod of optRes.data.modules) {
            const modLabel = pickField(locale, mod, "name");
            for (const cat of mod.categories) {
              freshMap[cat.id] = `${modLabel} — ${pickField(locale, cat, "name")}`;
              ids.push(cat.id);
            }
          }
          labelMap = freshMap;
          setCatLabels(freshMap);
          setAllCatIds(ids);
          targetCatIds = ids;
        }
      }
      const found: ExistingRegItem[] = [];
      const seenRegIds = new Set<string>();
      await Promise.all(
        targetCatIds.map(async (catId) => {
          const res = await fetchCategoryDetail(catId).catch(() => null);
          if (!res || !res.ok || !res.data) return;
          const regs = res.data.registrations ?? [];
          for (const reg of regs) {
            const regId = String(reg.id ?? "");
            if (!regId || seenRegIds.has(regId)) continue;
            const belongs =
              reg.member_id === member.id ||
              (Array.isArray(reg.team_members) &&
                reg.team_members.some((tm) => String(tm.member_id ?? "") === member.id));
            if (belongs && (reg.status === "REGISTERED" || reg.status === "CHECKED_IN")) {
              seenRegIds.add(regId);
              found.push({
                id: regId,
                categoryLabel: labelMap[catId] || pickField(locale, res.data, "name"),
                displayName: String(reg.display_name ?? ""),
              });
            }
          }
        }),
      );
      setExistingRegs(found);
      setLoadingRegs(false);
    }
  };

  const clearLocalSyncError = async (requestId: string) => {
    await localDb.registration_requests
      .update(requestId, { sync_error: undefined, previous_status: undefined })
      .catch(() => {});
    const staleRejected = await localDb.sync_outbox
      .where("entity_id")
      .equals(requestId)
      .toArray()
      .catch(() => []);
    for (const item of staleRejected) {
      if (item.entity_type === "RegistrationRequest" && item.status === "REJECTED") {
        await localDb.sync_outbox.delete(item.mutation_id).catch(() => {});
      }
    }
  };

  const runAction = async (
    req: IntakeStaffRequest,
    action: "approve" | "reject" | "undo",
    opts?: {
      note?: string;
      categoryIds?: string[];
      partnerLinks?: Record<string, string>;
      allowNonNew?: boolean;
      overrideCap?: boolean;
      confirmPayment?: boolean;
      playerLinks?: PlayerLinks;
      confirmDrawMade?: boolean;
    },
  ) => {
    const note = opts?.note ?? "";
    const askAboutPayment = (name: string) =>
      setPaymentGuard({
        name,
        confirm: () => void runAction(req, action, { ...opts, confirmPayment: true }),
      });
    setPaymentGuard(null);
    // Offline, the phone only knows about a payment when the server refused this action before.
    if (
      action === "undo" &&
      !isOnline &&
      !opts?.confirmPayment &&
      localSyncErrors.get(req.id) === "payment_exists"
    ) {
      askAboutPayment(req.full_name);
      return;
    }
    setBusyId(req.id);
    setError(null);
    setNotice(null);
    if (!isOnline) {
      await enqueueRequestAction({
        requestId: req.id,
        baseVersion: req.version,
        action,
        payload: {
          review_note: note,
          ...(action === "approve" && opts?.categoryIds ? { category_ids: opts.categoryIds } : {}),
          ...(action === "approve" && opts?.partnerLinks ? { partner_links: opts.partnerLinks } : {}),
          ...(action === "approve" && opts?.playerLinks ? { player_links: opts.playerLinks } : {}),
          ...(action === "approve" && opts?.confirmDrawMade ? { confirm_draw_made: true } : {}),
          ...(action === "approve" && opts?.allowNonNew ? { allow_non_new: true } : {}),
          ...(action === "approve" && opts?.overrideCap ? { override_cap: true } : {}),
          ...(opts?.confirmPayment ? { confirm_payment: true } : {}),
        },
        optimisticStatus:
          action === "approve" ? "APPROVED" : action === "reject" ? "REJECTED" : "UNDONE",
        summary: `${action}: ${req.full_name}`,
      });
      await refreshLocalState();
      setNotice(t("queuedOffline"));
      setBusyId(null);
      setApprovePanelId(null);
      setApproveOverrideCap(false);
      setRejectTarget(null);
      setUndoTarget(null);
      await load();
      return;
    }

    const res =
      action === "approve"
        ? await approveRequest(req.id, {
            base_version: req.version,
            review_note: note,
            ...(opts?.categoryIds ? { category_ids: opts.categoryIds } : {}),
            ...(opts?.partnerLinks && Object.keys(opts.partnerLinks).length
              ? { partner_links: opts.partnerLinks }
              : {}),
            ...(opts?.playerLinks ? { player_links: opts.playerLinks } : {}),
            ...(opts?.confirmDrawMade ? { confirm_draw_made: true } : {}),
            ...(opts?.allowNonNew ? { allow_non_new: true } : {}),
            ...(opts?.overrideCap ? { override_cap: true } : {}),
          })
        : action === "reject"
          ? await rejectRequest(req.id, { base_version: req.version, review_note: note })
          : await undoAutoAddedRequest(req.id, {
              base_version: req.version,
              review_note: note,
              ...(opts?.confirmPayment ? { confirm_payment: true } : {}),
            });
    setBusyId(null);
    if (!res.ok) {
      if (res.error === "payment_exists") {
        askAboutPayment(String(res.errorBody?.entry_name || req.full_name));
        return;
      }
      if (res.status === 409 && res.error === "entry_limit_exceeded") {
        setCapConflictByReq((prev) => ({ ...prev, [req.id]: parseCapErrorBody(res.errorBody) }));
        setError(formatConflictError(res.status, res.error, res.errorBody));
        if (action === "approve") setApprovePanelId(req.id);
        return;
      }
      setError(formatConflictError(res.status, res.error, res.errorBody));
      if (action === "approve" && res.error === "bracket_locked") {
        const again = () => void runAction(req, action, { ...opts, confirmDrawMade: true });
        setAddAfterDraw(() => again);
        return;
      }
      await load();
      return;
    }
    setNotice(t(`done.${action}`));
    setCapConflictByReq((prev) => {
      if (!(req.id in prev)) return prev;
      const next = { ...prev };
      delete next[req.id];
      return next;
    });
    await clearLocalSyncError(req.id);
    setApprovePanelId(null);
    setApproveOverrideCap(false);
    setRejectTarget(null);
    setRejectNote("");
    setUndoTarget(null);
    await load();
  };

  const unresolvedConflicts = mergeTarget
    ? MERGE_FIELDS.filter((field) => {
        const ex = fieldValue(mergeTarget.member, field);
        const inc = fieldValue(mergeTarget.req, field);
        return Boolean(ex && inc && ex !== inc && !fieldChoices[field]);
      })
    : [];

  const submitMerge = async (confirmPayment = false, confirmDrawMade = false) => {
    if (!mergeTarget || unresolvedConflicts.length > 0) return;
    const { req, member, mode } = mergeTarget;
    const askAboutPayment = (name: string) =>
      setPaymentGuard({ name, confirm: () => void submitMerge(true, confirmDrawMade) });
    setPaymentGuard(null);
    if (!isOnline && !confirmPayment && localSyncErrors.get(req.id) === "payment_exists") {
      askAboutPayment(req.full_name);
      return;
    }
    setBusyId(req.id);
    setError(null);
    if (!isOnline) {
      await enqueueRequestAction({
        requestId: req.id,
        baseVersion: req.version,
        action: mode === "correction" ? "apply_correction" : "merge",
        payload:
          mode === "correction"
            ? {
                target_member_id: member.id,
                field_choices: fieldChoices,
                add_category_ids: mergeAddCatIds,
                remove_registration_ids: mergeRemoveRegIds,
                review_note: mergeNote.trim(),
                ...(mergeOverrideCap ? { override_cap: true } : {}),
                ...(confirmPayment ? { confirm_payment: true } : {}),
              }
            : {
                target_member_id: member.id,
                field_choices: fieldChoices,
                add_items: mergeAddItems,
                review_note: mergeNote.trim(),
                ...(mergeOverrideCap ? { override_cap: true } : {}),
                ...(confirmPayment ? { confirm_payment: true } : {}),
              },
        optimisticStatus: mode === "correction" ? "APPROVED" : "MERGED",
        summary: `${mode}: ${req.full_name}`,
      });
      await refreshLocalState();
      setMergeTarget(null);
      setBusyId(null);
      setNotice(t("queuedOffline"));
      await load();
      return;
    }

    const res =
      mode === "correction"
        ? await applyCorrectionRequest(req.id, {
            base_version: req.version,
            target_member_id: member.id,
            field_choices: fieldChoices,
            add_category_ids: mergeAddCatIds,
            remove_registration_ids: mergeRemoveRegIds,
            review_note: mergeNote.trim(),
            ...(confirmDrawMade ? { confirm_draw_made: true } : {}),
            ...(mergeOverrideCap ? { override_cap: true } : {}),
            ...(confirmPayment ? { confirm_payment: true } : {}),
          })
        : await mergeRequest(req.id, {
            base_version: req.version,
            target_member_id: member.id,
            field_choices: fieldChoices,
            add_items: mergeAddItems,
            review_note: mergeNote.trim(),
            ...(confirmDrawMade ? { confirm_draw_made: true } : {}),
            ...(mergeOverrideCap ? { override_cap: true } : {}),
            ...(confirmPayment ? { confirm_payment: true } : {}),
          });
    setBusyId(null);
    if (!res.ok) {
      if (res.error === "payment_exists") {
        askAboutPayment(String(res.errorBody?.entry_name || req.full_name));
        return;
      }
      if (res.status === 409 && res.error === "entry_limit_exceeded") {
        setCapConflictByReq((prev) => ({ ...prev, [req.id]: parseCapErrorBody(res.errorBody) }));
        setError(formatConflictError(res.status, res.error, res.errorBody));
        return;
      }
      setError(formatConflictError(res.status, res.error, res.errorBody));
      if (res.error === "bracket_locked") {
        setAddAfterDraw(() => () => void submitMerge(confirmPayment, true));
        return;
      }
      if (res.status === 409) {
        setMergeTarget(null);
        await load();
      }
      return;
    }
    setCapConflictByReq((prev) => {
      if (!(req.id in prev)) return prev;
      const next = { ...prev };
      delete next[req.id];
      return next;
    });
    await clearLocalSyncError(req.id);
    setMergeTarget(null);
    setMergeOverrideCap(false);
    setNotice(mode === "correction" ? t("done.correction") : t("done.merge"));
    await load();
  };

  const formatSyncError = useCallback(
    (raw: string): string => {
      const clean = raw.trim();
      if (!clean || clean === "Rejected") return t("syncErrorCode.generic");
      if (clean === "REJECTED_FORBIDDEN" || clean === "forbidden") {
        return t("syncErrorCode.forbidden");
      }
      if (
        clean === "entry_limit_exceeded" ||
        clean === "already_reviewed" ||
        clean === "bracket_locked" ||
        clean === "payment_exists" ||
        clean === "already_entered" ||
        clean === "override_cap_forbidden" ||
        clean === "invalid_registration_transition" ||
        clean === "casual_bucket_forbidden" ||
        clean === "invalid_payload" ||
        clean === "not_found"
      ) {
        return t(`syncErrorCode.${clean}`);
      }
      if (/^[a-z0-9_]+$/i.test(clean)) {
        return t("syncErrorCode.generic");
      }
      return clean;
    },
    [t],
  );

  const countMap: Record<StatusFilter, number> = {
    WAITING: counts.waiting,
    AUTO_ADDED: counts.auto_added,
    APPROVED: counts.approved,
    MERGED: counts.merged,
    REJECTED: counts.rejected,
    UNDONE: counts.undone,
  };

  return (
    <div className="space-y-4">
      <div
        role="tablist"
        aria-label={tEdits("toggleLabel")}
        className="grid grid-cols-1 gap-1 rounded-xl bg-muted p-1 sm:grid-cols-2 lg:grid-cols-5"
      >
        <button
          type="button"
          role="tab"
          aria-selected={inboxSection === "intake"}
          onClick={() => setInboxSection("intake")}
          className={`min-h-12 rounded-lg px-3 text-base font-bold transition-colors ${
            inboxSection === "intake"
              ? "bg-background text-foreground shadow-xs"
              : "text-muted-foreground hover:text-foreground"
          }`}
        >
          {tEdits("togglePreRegistrations")} ({counts.waiting})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={inboxSection === "edits"}
          onClick={() => setInboxSection("edits")}
          className={`min-h-12 rounded-lg px-3 text-base font-bold transition-colors ${
            inboxSection === "edits"
              ? "bg-background text-foreground shadow-xs"
              : "text-muted-foreground hover:text-foreground"
          }`}
        >
          {tEdits("toggleEditSuggestions")} ({editPendingCount})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={inboxSection === "claims"}
          onClick={() => setInboxSection("claims")}
          className={`min-h-12 rounded-lg px-3 text-base font-bold transition-colors ${
            inboxSection === "claims"
              ? "bg-background text-foreground shadow-xs"
              : "text-muted-foreground hover:text-foreground"
          }`}
        >
          {tEdits("toggleIdentityClaims")} ({claimPendingCount})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={inboxSection === "receipts"}
          onClick={() => setInboxSection("receipts")}
          className={`min-h-12 rounded-lg px-3 text-base font-bold transition-colors ${
            inboxSection === "receipts"
              ? "bg-background text-foreground shadow-xs"
              : "text-muted-foreground hover:text-foreground"
          }`}
        >
          {tEdits("togglePaymentReceipts")} ({receiptPendingCount})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={inboxSection === "nominations"}
          onClick={() => setInboxSection("nominations")}
          className={`min-h-12 rounded-lg px-3 text-base font-bold transition-colors ${
            inboxSection === "nominations"
              ? "bg-background text-foreground shadow-xs"
              : "text-muted-foreground hover:text-foreground"
          }`}
        >
          {tNom("inboxTab")} ({nominationPendingCount})
        </button>
      </div>

      {inboxSection === "edits" ? (
        <EditSuggestionsPanel
          festivalSlug={slug}
          canOverrideCap={Boolean(canOverrideCap)}
          onCountsChange={handleEditCountsChange}
        />
      ) : inboxSection === "claims" ? (
        <IdentityClaimsPanel
          festivalSlug={slug}
          onCountsChange={handleClaimCountsChange}
        />
      ) : inboxSection === "receipts" ? (
        <PaymentReceiptsPanel
          festivalSlug={slug}
          canManageFestival={Boolean(canOverrideCap)}
          refreshKey={receiptsRefreshKey}
          onCountsChange={handleReceiptCountsChange}
          onMutated={onReceiptMutated}
        />
      ) : inboxSection === "nominations" ? (
        <TalentNominationsPanel
          festivalSlug={slug}
          onCountsChange={handleNominationCountsChange}
        />
      ) : (
        <>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-2">
          {(["WAITING", "AUTO_ADDED", "APPROVED", "MERGED", "REJECTED", "UNDONE"] as StatusFilter[]).map(
            (st) => (
              <button
                key={st}
                type="button"
                onClick={() => setStatusFilter(st)}
                className={`min-h-12 rounded-full border px-4 text-sm font-semibold ${
                  statusFilter === st
                    ? "border-primary bg-primary text-primary-foreground"
                    : "border-border bg-card hover:bg-muted"
                }`}
              >
                {t(`status.${st}`)} ({countMap[st]})
              </button>
            ),
          )}
        </div>
        <button
          type="button"
          onClick={() => {
            void load();
            void onRefreshEditsCount?.();
            void onRefreshExtraCounts?.();
          }}
          className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-sm font-semibold hover:bg-muted"
        >
          <RefreshCw className="h-4 w-4" />
          {t("refresh")}
        </button>
      </div>

      {/* Request type filter pills */}
      <div className="flex flex-wrap gap-2">
        {(["ALL", "NEW", "ADD_EVENTS", "CORRECTION"] as TypeFilter[]).map((tf) => (
          <button
            key={tf}
            type="button"
            onClick={() => setTypeFilter(tf)}
            className={`min-h-12 rounded-full border px-3.5 text-sm font-semibold ${
              typeFilter === tf
                ? "border-foreground bg-foreground text-background"
                : "border-border bg-background hover:bg-muted"
            }`}
          >
            {t(`filterType.${tf}`)}
          </button>
        ))}
      </div>

      <input
        type="search"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        placeholder={t("searchPlaceholder")}
        className="min-h-12 w-full rounded-lg border border-border bg-background px-4 text-base"
      />

      {notice && (
        <p role="status" className="rounded-lg border border-emerald-300 bg-emerald-50 p-3 text-base text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-100">
          {notice}
        </p>
      )}
      {error && (
        <p role="alert" className="rounded-lg border border-rose-300 bg-rose-50 p-3 text-base text-rose-900 dark:bg-rose-950/40 dark:text-rose-100">
          {error}
        </p>
      )}

      {loading ? (
        <div className="h-32 animate-pulse rounded-xl border border-border bg-card" />
      ) : rows.length === 0 ? (
        <div className="rounded-xl border border-border bg-card p-6 text-center text-base text-muted-foreground">
          {t("empty")}
        </div>
      ) : (
        <div className="space-y-4">
          {rows.map((req) => {
            const isSyncPending = pendingLocalIds.has(req.id);
            const syncError = localSyncErrors.get(req.id);
            const items = asItems(req.items);
            const warnings = asWarnings(req.warnings);
            const candidates = (req.candidate_matches ?? []).map(asMemberMatch);
            const matchedSummary = req.matched_member_summary
              ? asMemberMatch(req.matched_member_summary)
              : null;
            const canAct = req.status === "WAITING" || req.status === "AUTO_ADDED";
            const submittedPhoneDisplay = req.submitted_by_phone || req.submitted_by_phone_raw;
            const rawDiffers =
              req.phone && req.phone_raw && req.phone_raw !== req.phone;
            const submittedRawDiffers =
              req.submitted_by_phone &&
              req.submitted_by_phone_raw &&
              req.submitted_by_phone_raw !== req.submitted_by_phone;
            const approveOpen = approvePanelId === req.id;

            return (
              <div key={req.id} className="space-y-3 rounded-xl border border-border bg-card p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="font-heading text-lg font-bold">{req.full_name}</h3>
                      <span className="rounded bg-muted px-2 py-0.5 font-mono text-sm">
                        {req.reference_code}
                      </span>
                      <span className="rounded-full bg-primary/10 px-2.5 py-0.5 text-sm font-semibold text-primary">
                        {t(`type.${req.request_type}`)}
                      </span>
                      {isSyncPending && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-0.5 text-sm font-semibold text-amber-900">
                          <Clock className="h-3.5 w-3.5" />
                          {t("syncPending")}
                        </span>
                      )}
                      {syncError && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-rose-100 px-2.5 py-0.5 text-sm font-semibold text-rose-900 dark:bg-rose-950/60 dark:text-rose-200">
                          <AlertTriangle className="h-3.5 w-3.5" />
                          {t("syncError")}
                        </span>
                      )}
                    </div>
                    {syncError && (
                      <p
                        role="alert"
                        className="rounded-lg border border-rose-300 bg-rose-50 px-3 py-2 text-sm font-medium text-rose-900 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-100"
                      >
                        <strong>{t("syncError")}:</strong> {formatSyncError(syncError)}
                      </p>
                    )}
                    <p className="text-base text-muted-foreground">
                      {[
                        req.father_or_spouse_name,
                        req.village_unit,
                        req.district,
                        req.phone || req.phone_raw,
                      ]
                        .filter(Boolean)
                        .join(" · ") || "—"}
                    </p>
                    {rawDiffers && (
                      <p className="text-sm text-muted-foreground">
                        {t("field.phoneRaw")}: {req.phone_raw}
                      </p>
                    )}
                    {req.is_on_behalf && (
                      <p className="text-sm text-muted-foreground">
                        {t("submittedBy")}: {req.submitted_by_name} {submittedPhoneDisplay}
                        {submittedRawDiffers ? ` (${req.submitted_by_phone_raw})` : ""}
                      </p>
                    )}
                  </div>
                </div>

                {/* Matched member summary */}
                {matchedSummary && (
                  <div className="rounded-lg border border-sky-200 bg-sky-50/60 px-3 py-2 text-sm dark:border-sky-900 dark:bg-sky-950/30">
                    <span className="font-semibold">{t("matchedMember")}:</span>{" "}
                    {[
                      matchedSummary.full_name,
                      matchedSummary.father_or_spouse_name,
                      matchedSummary.village_unit,
                      matchedSummary.phone,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </div>
                )}

                {/* Finalized review metadata */}
                {(req.reviewed_by_name || req.reviewed_at || req.review_note) && (
                  <div className="rounded-lg border border-border bg-muted/30 px-3 py-2 text-sm">
                    <p className="font-medium">
                      {t("reviewedBy", {
                        name: req.reviewed_by_name || "—",
                        time: formatDateTime(req.reviewed_at, locale) || "—",
                      })}
                    </p>
                    {req.review_note && (
                      <p className="mt-0.5 text-muted-foreground">{req.review_note}</p>
                    )}
                  </div>
                )}

                {warnings.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {warnings.map((w, idx) => {
                      const code = String(w.code);
                      const isCap = code === "entry_limit_exceeded";
                      let label = t.has(`warning.${code}`) ? t(`warning.${code}`) : code;
                      if (
                        isCap &&
                        w.current != null &&
                        w.combined != null &&
                        w.limit != null
                      ) {
                        const bucket =
                          String(w.bucket ?? "sports").toLowerCase() === "cultural"
                            ? t("bucketCultural")
                            : t("bucketSports");
                        label = t("capWarningDetail", {
                          bucket,
                          current: Number(w.current),
                          combined: Number(w.combined),
                          limit: Number(w.limit),
                        });
                      }
                      return (
                        <span
                          key={idx}
                          className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-sm font-semibold ${
                            isCap
                              ? "border border-amber-400 bg-amber-100 text-amber-950 dark:border-amber-700 dark:bg-amber-900/50 dark:text-amber-100"
                              : "bg-amber-100 font-medium text-amber-900 dark:bg-amber-950/60 dark:text-amber-200"
                          }`}
                        >
                          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
                          {label}
                        </span>
                      );
                    })}
                  </div>
                )}

                {items.length > 0 && (
                  <ul className="space-y-1.5 text-base">
                    {items.map((item, idx) => {
                      const pPhone = item.partner_phone || item.partner_phone_raw;
                      const pRawDiffers =
                        item.partner_phone &&
                        item.partner_phone_raw &&
                        item.partner_phone_raw !== item.partner_phone;
                      return (
                        <li key={idx} className="space-y-1 rounded-lg bg-muted/40 px-3 py-2">
                          <div>
                            <strong>{pickField(locale, item, "module_label")}</strong> —{" "}
                            {pickField(locale, item, "category_label")}
                            {item.team_mode === "FIND_TEAM" ? ` (${t("lookingForTeam")})` : ""}
                            {item.partner_mode === "LOOKING"
                              ? ` (${t("lookingForPartner")})`
                              : ""}
                            {item.partner_mode === "NAMED" && item.partner_name
                              ? ` (${item.partner_name}${pPhone ? `, ${pPhone}` : ""}${
                                  pRawDiffers ? ` [${item.partner_phone_raw}]` : ""
                                })`
                              : ""}
                          </div>
                          {item.team_mode === "HAVE_TEAM" && (
                            <p className="break-words text-base">
                              {t("teamPlayers", {
                                team: item.team_name || "—",
                                count: (item.team_players ?? []).length + 1,
                              })}{" "}
                              {(item.team_players ?? []).join(", ")}
                            </p>
                          )}
                          {item.performance_title && (
                            <p className="text-sm text-muted-foreground">
                              {t("performanceTitle")}: “{item.performance_title}”
                            </p>
                          )}
                          {(() => {
                            const extra = item as IntakeItemWithExtras;
                            const entries = readableIntakeAnswers(
                              locale,
                              catPrompts[item.category_id ?? ""] ?? [],
                              extra.custom_responses,
                            );
                            const hasRules = Boolean(
                              extra.rules_declaration_accepted ||
                                extra.rules_declaration_accepted_at,
                            );
                            if (entries.length === 0 && !hasRules) return null;
                            return (
                              <div className="space-y-1.5 rounded-lg border border-border/70 bg-background/80 p-2.5 text-base">
                                {entries.length > 0 ? (
                                  <div className="space-y-1">
                                    <p className="font-semibold text-foreground">
                                      {tPrint("requestsCustomAnswersHeading")}
                                    </p>
                                    <dl className="space-y-0.5">
                                      {entries.map(({ key, label, value }) => (
                                        <div key={key} className="flex flex-wrap gap-x-2">
                                          <dt className="font-medium text-muted-foreground">{label}:</dt>
                                          <dd className="break-words text-foreground">{value}</dd>
                                        </div>
                                      ))}
                                    </dl>
                                  </div>
                                ) : null}
                                {hasRules ? (
                                  <p className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 px-3 py-0.5 text-base font-medium text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
                                    <Check className="h-4 w-4 shrink-0" aria-hidden="true" />
                                    {tPrint("requestsRulesAccepted")}
                                  </p>
                                ) : null}
                              </div>
                            );
                          })()}
                          {item.warnings && item.warnings.length > 0 && (
                            <div className="flex flex-wrap gap-1.5">
                              {item.warnings.map((wc, wi) => (
                                <span
                                  key={wi}
                                  className="rounded-full bg-amber-100 px-2.5 py-0.5 text-sm font-medium text-amber-900 dark:bg-amber-950/60 dark:text-amber-200"
                                >
                                  {t.has(`warning.${wc}`) ? t(`warning.${wc}`) : wc}
                                </span>
                              ))}
                            </div>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                )}

                {req.correction_note && (
                  <p className="rounded-lg border border-border bg-background p-3 text-base">
                    {req.correction_note}
                  </p>
                )}

                {/* Candidate matches (actions strictly gated to WAITING / AUTO_ADDED) */}
                {candidates.length > 0 && (
                  <div className="space-y-2 rounded-lg border border-amber-300 bg-amber-50/50 p-3 dark:bg-amber-950/20">
                    <p className="text-sm font-semibold">{t("possibleMatches")}</p>
                    {candidates.map((cand) => (
                      <div
                        key={cand.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-card p-3"
                      >
                        <div className="space-y-1 text-sm">
                          <p className="text-base font-semibold">{cand.full_name}</p>
                          <p className="text-muted-foreground">
                            {[
                              cand.father_or_spouse_name,
                              cand.village_unit,
                              cand.district,
                              cand.phone,
                            ]
                              .filter(Boolean)
                              .join(" · ")}
                          </p>
                          {cand.match_reasons && cand.match_reasons.length > 0 && (
                            <div className="flex flex-wrap gap-1.5">
                              {cand.match_reasons.map((mr) => (
                                <span
                                  key={mr}
                                  className="rounded bg-muted px-2 py-0.5 text-sm font-medium"
                                >
                                  {t.has(`matchReason.${mr}`) ? t(`matchReason.${mr}`) : mr}
                                </span>
                              ))}
                            </div>
                          )}
                          {cand.existing_category_ids && cand.existing_category_ids.length > 0 && (
                            <p className="text-muted-foreground">
                              {t("alreadyIn")}:{" "}
                              {cand.existing_category_ids
                                .map((id) => catLabels[id] || id.slice(0, 8))
                                .join(", ")}
                            </p>
                          )}
                        </div>
                        {canAct && (
                          <button
                            type="button"
                            onClick={() =>
                              void openMerge(
                                req,
                                cand,
                                req.request_type === "CORRECTION" ? "correction" : "merge",
                              )
                            }
                            className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground"
                          >
                            <GitMerge className="h-4 w-4" />
                            {req.request_type === "CORRECTION"
                              ? t("applyCorrection")
                              : t("mergeBtn")}
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {/* Selective Approve panel for WAITING requests */}
                {approveOpen && req.status === "WAITING" && (
                  <div className="space-y-3 rounded-lg border border-emerald-300 bg-emerald-50/40 p-4 dark:bg-emerald-950/20">
                    <p className="text-base font-semibold">{t("approveOptionsTitle")}</p>
                    {items.length > 0 && (
                      <div className="space-y-2">
                        {items.map((item, idx) => {
                          if (!item.category_id) return null;
                          const catId = item.category_id;
                          const checked = approveCatIds.includes(catId);
                          return (
                            <div key={`${catId}-${idx}`} className="space-y-2 rounded-lg bg-card p-3">
                              <label className="flex min-h-12 cursor-pointer items-center gap-3 text-base">
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  onChange={() =>
                                    setApproveCatIds((prev) =>
                                      prev.includes(catId)
                                        ? prev.filter((x) => x !== catId)
                                        : [...prev, catId],
                                    )
                                  }
                                  className="h-5 w-5"
                                />
                                <span>
                                  <strong>{pickField(locale, item, "module_label")}</strong> —{" "}
                                  {pickField(locale, item, "category_label")}
                                </span>
                              </label>
                              {checked &&
                                (req.team_player_matches ?? [])
                                  .filter((m) => m.category_id === catId)
                                  .map((m) => m.index)
                                  .filter((n, i, all) => all.indexOf(n) === i)
                                  .map((playerIdx) => (
                                    <label key={playerIdx} className="block space-y-1 sm:pl-8">
                                      <span className="text-base text-muted-foreground">
                                        {t("partnerLinkOptional", {
                                          name: item.team_players?.[playerIdx] || "—",
                                        })}
                                      </span>
                                      <select
                                        value={approvePlayerLinks[catId]?.[playerIdx] ?? ""}
                                        onChange={(e) =>
                                          setApprovePlayerLinks((prev) => ({
                                            ...prev,
                                            [catId]: { ...prev[catId], [playerIdx]: e.target.value },
                                          }))
                                        }
                                        className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                                      >
                                        <option value="">{t("partnerKeepAsName")}</option>
                                        {(req.team_player_matches ?? [])
                                          .filter(
                                            (m) => m.category_id === catId && m.index === playerIdx,
                                          )
                                          .map((m) => (
                                            <option key={m.id} value={m.id}>
                                              {[m.full_name, m.village_unit, m.father_or_spouse_name]
                                                .filter(Boolean)
                                                .join(" · ")}
                                            </option>
                                          ))}
                                      </select>
                                    </label>
                                  ))}
                              {checked && item.partner_mode === "NAMED" && (
                                <label className="block space-y-1 pl-8">
                                  <span className="text-sm text-muted-foreground">
                                    {t("partnerLinkOptional", {
                                      name: item.partner_name || "—",
                                    })}
                                  </span>
                                  <select
                                    value={approvePartnerLinks[catId] ?? ""}
                                    onChange={(e) =>
                                      setApprovePartnerLinks((prev) => ({
                                        ...prev,
                                        [catId]: e.target.value,
                                      }))
                                    }
                                    className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                                  >
                                    <option value="">{t("partnerKeepAsName")}</option>
                                    {partnerChoices.map((p) => (
                                      <option key={p.id} value={p.id}>
                                        {[p.full_name, p.village_unit, p.father_or_spouse_name]
                                          .filter(Boolean)
                                          .join(" · ")}
                                      </option>
                                    ))}
                                  </select>
                                </label>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    )}
                    {req.request_type !== "NEW" && (
                      <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-lg border border-amber-300 bg-amber-50/70 px-3 text-sm dark:bg-amber-950/30">
                        <input
                          type="checkbox"
                          checked={approveAllowNonNew}
                          onChange={(e) => setApproveAllowNonNew(e.target.checked)}
                          className="h-5 w-5"
                        />
                        <span>{t("confirmAllowNonNew")}</span>
                      </label>
                    )}
                    {(getCapWarning(warnings) || capConflictByReq[req.id]) && (() => {
                      const cap = capConflictByReq[req.id] ?? getCapWarning(warnings);
                      const bucketLabel =
                        cap?.bucket === "cultural" ? t("bucketCultural") : t("bucketSports");
                      return (
                        <div className="space-y-2 rounded-lg border border-amber-400 bg-amber-50/90 p-3 dark:border-amber-700 dark:bg-amber-950/40">
                          {cap &&
                            cap.current != null &&
                            cap.combined != null &&
                            cap.limit != null && (
                              <p className="flex items-start gap-2 text-sm font-semibold text-amber-950 dark:text-amber-100">
                                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                                <span>
                                  {t("capWarningDetail", {
                                    bucket: bucketLabel,
                                    current: cap.current,
                                    combined: cap.combined,
                                    limit: cap.limit,
                                  })}
                                </span>
                              </p>
                            )}
                          <label className="flex min-h-12 cursor-pointer items-start gap-3">
                            <input
                              type="checkbox"
                              checked={approveOverrideCap}
                              onChange={(e) => setApproveOverrideCap(e.target.checked)}
                              className="mt-1 h-5 w-5"
                            />
                            <span>
                              <span className="block text-base font-semibold text-foreground">
                                {t("overrideCapToggle")}
                              </span>
                              <span className="block text-sm text-muted-foreground">
                                {t("overrideCapHint")}
                              </span>
                            </span>
                          </label>
                          {approveOverrideCap && (
                            <p className="rounded bg-amber-100 px-3 py-2 text-sm font-semibold text-amber-950 dark:bg-amber-900/50 dark:text-amber-100">
                              {t("overrideCapConfirm")}
                            </p>
                          )}
                        </div>
                      );
                    })()}
                    <input
                      type="text"
                      maxLength={300}
                      value={approveNote}
                      onChange={(e) => setApproveNote(e.target.value)}
                      placeholder={t("reviewNotePlaceholder")}
                      className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                    />
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        disabled={
                          busyId === req.id ||
                          (req.request_type !== "NEW" && !approveAllowNonNew)
                        }
                        onClick={() =>
                          void runAction(req, "approve", {
                            note: approveNote,
                            categoryIds: items.length > 0 ? approveCatIds : undefined,
                            partnerLinks: Object.fromEntries(
                              Object.entries(approvePartnerLinks).filter(([, v]) => Boolean(v)),
                            ),
                            playerLinks: Object.fromEntries(
                              Object.entries(approvePlayerLinks).map(([cat, links]) => [
                                cat,
                                Object.fromEntries(Object.entries(links).filter(([, v]) => v)),
                              ]),
                            ),
                            allowNonNew: approveAllowNonNew,
                            overrideCap: approveOverrideCap,
                          })
                        }
                        className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-emerald-600 px-4 text-base font-semibold text-white disabled:opacity-60"
                      >
                        <Check className="h-4 w-4" />
                        {t("confirmApprove")}
                      </button>
                      <button
                        type="button"
                        onClick={() => setApprovePanelId(null)}
                        className="min-h-12 rounded-lg border border-border px-4 text-base font-semibold"
                      >
                        {t("cancel")}
                      </button>
                    </div>
                  </div>
                )}

                {/* Manual existing-member picker (for empty candidate_matches or AUTO_ADDED merge) */}
                {manualPickerReqId === req.id && canAct && (
                  <div className="space-y-3 rounded-lg border border-border bg-muted/20 p-3">
                    <p className="text-sm font-semibold">{t("manualMemberSearch")}</p>
                    <div className="flex flex-wrap gap-2">
                      <input
                        type="search"
                        value={manualQuery}
                        onChange={(e) => setManualQuery(e.target.value)}
                        placeholder={t("manualSearchPlaceholder")}
                        className="min-h-12 flex-1 rounded-lg border border-border bg-background px-3 text-base"
                      />
                      <button
                        type="button"
                        disabled={manualSearching}
                        onClick={() => void searchManualMembers(manualQuery)}
                        className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground"
                      >
                        <Search className="h-4 w-4" />
                        {t("findMemberBtn")}
                      </button>
                    </div>
                    {manualResults.length > 0 && (
                      <div className="space-y-2">
                        {manualResults.map((m) => (
                          <div
                            key={m.id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-card p-3"
                          >
                            <div className="text-sm">
                              <p className="text-base font-semibold">{m.full_name}</p>
                              <p className="text-muted-foreground">
                                {[m.father_or_spouse_name, m.village_unit, m.district, m.phone]
                                  .filter(Boolean)
                                  .join(" · ")}
                              </p>
                            </div>
                            <button
                              type="button"
                              onClick={() =>
                                void openMerge(
                                  req,
                                  m,
                                  req.request_type === "CORRECTION" ? "correction" : "merge",
                                )
                              }
                              className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground"
                            >
                              <GitMerge className="h-4 w-4" />
                              {req.request_type === "CORRECTION"
                                ? t("applyCorrection")
                                : t("mergeBtn")}
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {/* Action row */}
                <div className="flex flex-wrap gap-2 pt-1">
                  {req.status === "WAITING" && (
                    <>
                      <button
                        type="button"
                        disabled={busyId === req.id}
                        onClick={() =>
                          needsChoices(req) ? openApprovePanel(req) : void runAction(req, "approve")
                        }
                        className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-emerald-600 px-4 text-base font-semibold text-white disabled:opacity-60"
                      >
                        <Check className="h-4 w-4" />
                        {t("approveNew")}
                      </button>
                      <button
                        type="button"
                        disabled={busyId === req.id}
                        onClick={() => {
                          setManualPickerReqId((prev) => (prev === req.id ? null : req.id));
                          setManualQuery(req.full_name);
                          setManualResults([]);
                        }}
                        className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold hover:bg-muted"
                      >
                        <GitMerge className="h-4 w-4" />
                        {t("findExistingBtn")}
                      </button>
                      <button
                        type="button"
                        disabled={busyId === req.id}
                        onClick={() => {
                          setRejectTarget(req);
                          setRejectNote("");
                        }}
                        className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-rose-300 px-4 text-base font-semibold text-rose-700"
                      >
                        <X className="h-4 w-4" />
                        {t("rejectBtn")}
                      </button>
                    </>
                  )}
                  {req.status === "AUTO_ADDED" && (
                    <>
                      <button
                        type="button"
                        disabled={busyId === req.id}
                        onClick={() => {
                          setManualPickerReqId((prev) => (prev === req.id ? null : req.id));
                          setManualQuery(req.full_name);
                          setManualResults([]);
                        }}
                        className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold hover:bg-muted"
                      >
                        <GitMerge className="h-4 w-4" />
                        {t("findExistingBtn")}
                      </button>
                      <button
                        type="button"
                        disabled={busyId === req.id}
                        onClick={() => setUndoTarget(req)}
                        className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-rose-300 px-4 text-base font-semibold text-rose-700"
                      >
                        <Undo2 className="h-4 w-4" />
                        {t("undoAutoAdded")}
                      </button>
                    </>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Side-by-side Merge / Correction Modal */}
      {mergeTarget && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="merge-modal-title"
          onClick={() => setMergeTarget(null)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        >
          <div
            ref={activeModalRef}
            tabIndex={-1}
            onClick={(e) => e.stopPropagation()}
            className="max-h-[90vh] w-full max-w-2xl space-y-4 overflow-y-auto rounded-2xl bg-card p-6 focus:outline-none"
          >
            <h3 id="merge-modal-title" className="font-heading text-xl font-bold">
              {t("mergeModalTitle")}
            </h3>
            <div className="space-y-3">
              {MERGE_FIELDS.map((field) => {
                const exVal = fieldValue(mergeTarget.member, field);
                const incVal = fieldValue(mergeTarget.req, field);
                if (!exVal && !incVal) return null;
                const same = exVal === incVal;
                const phoneInvalidKeepSaved =
                  field === "phone" && isPhoneInvalidKeepSaved(mergeTarget.req, mergeTarget.member);
                const isConflictUnset = Boolean(exVal && incVal && !same && !fieldChoices[field]);
                return (
                  <div
                    key={field}
                    className={`rounded-lg border p-3 ${
                      isConflictUnset ? "border-amber-500 bg-amber-50/40 dark:bg-amber-950/20" : "border-border"
                    }`}
                  >
                    <p className="mb-2 text-sm font-semibold">{t(`field.${field}`)}</p>
                    {same ? (
                      <p className="text-base">{exVal}</p>
                    ) : (
                      <>
                        <div className="grid gap-2 sm:grid-cols-2">
                          <label className="flex min-h-12 cursor-pointer items-center gap-2 rounded border border-border bg-background p-2">
                            <input
                              type="radio"
                              name={`merge-${field}`}
                              checked={fieldChoices[field] === "existing"}
                              onChange={() =>
                                setFieldChoices((prev) => ({ ...prev, [field]: "existing" }))
                              }
                              className="h-5 w-5"
                            />
                            <span>
                              <strong className="block text-sm text-muted-foreground">
                                {t("keepExisting")}
                              </strong>
                              {exVal || "—"}
                            </span>
                          </label>
                          <label
                            className={`flex min-h-12 items-center gap-2 rounded border border-border bg-background p-2 ${
                              phoneInvalidKeepSaved
                                ? "cursor-not-allowed opacity-60"
                                : "cursor-pointer"
                            }`}
                          >
                            <input
                              type="radio"
                              name={`merge-${field}`}
                              disabled={phoneInvalidKeepSaved}
                              checked={fieldChoices[field] === "incoming"}
                              onChange={() =>
                                setFieldChoices((prev) => ({ ...prev, [field]: "incoming" }))
                              }
                              className="h-5 w-5"
                            />
                            <span>
                              <strong className="block text-sm text-muted-foreground">
                                {t("useIncoming")}
                              </strong>
                              {incVal || "—"}
                            </span>
                          </label>
                        </div>
                        {phoneInvalidKeepSaved && (
                          <p className="mt-2 text-sm font-medium text-amber-800 dark:text-amber-200">
                            {t("phoneInvalidKeepSaved")}
                          </p>
                        )}
                      </>
                    )}
                  </div>
                );
              })}
            </div>

            {mergeTarget.mode === "merge" ? (
              <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-lg border border-border px-3 text-base">
                <input
                  type="checkbox"
                  checked={mergeAddItems}
                  onChange={(e) => setMergeAddItems(e.target.checked)}
                  className="h-5 w-5"
                />
                <span>{t("addItemsToggle")}</span>
              </label>
            ) : (
              <div className="space-y-3 rounded-lg border border-border p-3">
                {asItems(mergeTarget.req.items).length > 0 && (
                  <div className="space-y-1.5">
                    <p className="text-sm font-semibold">{t("addCategoriesLabel")}</p>
                    {asItems(mergeTarget.req.items).map((item, idx) => {
                      if (!item.category_id) return null;
                      const catId = item.category_id;
                      return (
                        <label
                          key={`${catId}-${idx}`}
                          className="flex min-h-12 cursor-pointer items-center gap-2 text-base"
                        >
                          <input
                            type="checkbox"
                            checked={mergeAddCatIds.includes(catId)}
                            onChange={() =>
                              setMergeAddCatIds((prev) =>
                                prev.includes(catId)
                                  ? prev.filter((x) => x !== catId)
                                  : [...prev, catId],
                              )
                            }
                            className="h-5 w-5"
                          />
                          <span>
                            {item.module_label} — {item.category_label}
                          </span>
                        </label>
                      );
                    })}
                  </div>
                )}
                {loadingRegs ? (
                  <p className="text-sm text-muted-foreground">{t("loadingEntries")}</p>
                ) : (
                  existingRegs.length > 0 && (
                    <div className="space-y-1.5">
                      <p className="text-sm font-semibold">{t("removeEntriesLabel")}</p>
                      {existingRegs.map((reg) => (
                        <label
                          key={reg.id}
                          className="flex min-h-12 cursor-pointer items-center gap-2 text-base"
                        >
                          <input
                            type="checkbox"
                            checked={mergeRemoveRegIds.includes(reg.id)}
                            onChange={() =>
                              setMergeRemoveRegIds((prev) =>
                                prev.includes(reg.id)
                                  ? prev.filter((x) => x !== reg.id)
                                  : [...prev, reg.id],
                              )
                            }
                            className="h-5 w-5"
                          />
                          <span>
                            {reg.categoryLabel} ({reg.displayName})
                          </span>
                        </label>
                      ))}
                    </div>
                  )
                )}
              </div>
            )}

            {(getCapWarning(asWarnings(mergeTarget.req.warnings)) ||
              capConflictByReq[mergeTarget.req.id]) &&
              (() => {
                const cap =
                  capConflictByReq[mergeTarget.req.id] ??
                  getCapWarning(asWarnings(mergeTarget.req.warnings));
                const bucketLabel =
                  cap?.bucket === "cultural" ? t("bucketCultural") : t("bucketSports");
                return (
                  <div className="space-y-2 rounded-lg border border-amber-400 bg-amber-50/90 p-3 dark:border-amber-700 dark:bg-amber-950/40">
                    {cap &&
                      cap.current != null &&
                      cap.combined != null &&
                      cap.limit != null && (
                        <p className="flex items-start gap-2 text-sm font-semibold text-amber-950 dark:text-amber-100">
                          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                          <span>
                            {t("capWarningDetail", {
                              bucket: bucketLabel,
                              current: cap.current,
                              combined: cap.combined,
                              limit: cap.limit,
                            })}
                          </span>
                        </p>
                      )}
                    <label className="flex min-h-12 cursor-pointer items-start gap-3">
                      <input
                        type="checkbox"
                        checked={mergeOverrideCap}
                        onChange={(e) => setMergeOverrideCap(e.target.checked)}
                        className="mt-1 h-5 w-5"
                      />
                      <span>
                        <span className="block text-base font-semibold text-foreground">
                          {t("overrideCapToggle")}
                        </span>
                        <span className="block text-sm text-muted-foreground">
                          {t("overrideCapHint")}
                        </span>
                      </span>
                    </label>
                    {mergeOverrideCap && (
                      <p className="rounded bg-amber-100 px-3 py-2 text-sm font-semibold text-amber-950 dark:bg-amber-900/50 dark:text-amber-100">
                        {t("overrideCapConfirm")}
                      </p>
                    )}
                  </div>
                );
              })()}

            {error && (
              <p
                role="alert"
                className="rounded-lg border border-rose-300 bg-rose-50 p-3 text-base text-rose-900 dark:bg-rose-950/40 dark:text-rose-100"
              >
                {error}
              </p>
            )}

            <input
              type="text"
              maxLength={300}
              value={mergeNote}
              onChange={(e) => setMergeNote(e.target.value)}
              placeholder={t("reviewNotePlaceholder")}
              className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
            />

            {unresolvedConflicts.length > 0 && (
              <p role="alert" className="text-sm font-semibold text-amber-800 dark:text-amber-200">
                {t("error.resolveConflicts", { count: unresolvedConflicts.length })}
              </p>
            )}

            <div className="grid gap-2 sm:grid-cols-2">
              <button
                type="button"
                onClick={() => void submitMerge()}
                disabled={busyId === mergeTarget.req.id || unresolvedConflicts.length > 0}
                className="min-h-12 rounded-lg bg-primary px-4 text-base font-semibold text-primary-foreground disabled:opacity-50"
              >
                {mergeTarget.mode === "correction" ? t("applyCorrection") : t("confirmMerge")}
              </button>
              <button
                type="button"
                onClick={() => setMergeTarget(null)}
                className="min-h-12 rounded-lg border border-border px-4 text-base font-semibold"
              >
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Reject confirm modal */}
      {rejectTarget && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="reject-modal-title"
          onClick={() => setRejectTarget(null)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        >
          <div
            ref={activeModalRef}
            tabIndex={-1}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md space-y-4 rounded-2xl bg-card p-6 focus:outline-none"
          >
            <h3 id="reject-modal-title" className="font-heading text-lg font-bold">
              {t("rejectConfirmTitle")}
            </h3>
            <input
              type="text"
              maxLength={300}
              value={rejectNote}
              onChange={(e) => setRejectNote(e.target.value)}
              placeholder={t("rejectNotePlaceholder")}
              className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
            />
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => void runAction(rejectTarget, "reject", { note: rejectNote })}
                className="min-h-12 rounded-lg bg-rose-600 px-4 text-base font-semibold text-white"
              >
                {t("rejectBtn")}
              </button>
              <button
                type="button"
                onClick={() => setRejectTarget(null)}
                className="min-h-12 rounded-lg border border-border px-4 text-base font-semibold"
              >
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Undo confirm modal */}
      {undoTarget && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="undo-modal-title"
          onClick={() => setUndoTarget(null)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        >
          <div
            ref={activeModalRef}
            tabIndex={-1}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md space-y-4 rounded-2xl bg-card p-6 focus:outline-none"
          >
            <h3 id="undo-modal-title" className="font-heading text-lg font-bold">
              {t("undoConfirmTitle")}
            </h3>
            <p className="text-base text-muted-foreground">{t("undoConfirmBody")}</p>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => void runAction(undoTarget, "undo")}
                className="min-h-12 rounded-lg bg-rose-600 px-4 text-base font-semibold text-white"
              >
                {t("undoAutoAdded")}
              </button>
              <button
                type="button"
                onClick={() => setUndoTarget(null)}
                className="min-h-12 rounded-lg border border-border px-4 text-base font-semibold"
              >
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* The entry to remove has a payment */}
      {paymentGuard && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="payment-modal-title"
          onClick={() => setPaymentGuard(null)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        >
          <div
            ref={paymentModalRef}
            tabIndex={-1}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md space-y-4 rounded-2xl bg-card p-6 focus:outline-none"
          >
            <h3 id="payment-modal-title" className="font-heading text-lg font-bold">
              {t("paymentGuardTitle")}
            </h3>
            <p className="break-words text-base text-muted-foreground">
              {t("paymentGuardBody", { name: paymentGuard.name })}
            </p>
            <div className="flex flex-col gap-2">
              <button
                type="button"
                onClick={paymentGuard.confirm}
                className="min-h-12 rounded-lg bg-rose-600 px-4 text-base font-semibold text-white"
              >
                {t("paymentGuardConfirm")}
              </button>
              <button
                type="button"
                onClick={() => setPaymentGuard(null)}
                className="min-h-12 rounded-lg border border-border px-4 text-base font-semibold"
              >
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Locked-draw guidance modal */}
      {lockedModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="locked-modal-title"
          onClick={() => setLockedModalOpen(false)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        >
          <div
            ref={activeModalRef}
            tabIndex={-1}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md space-y-4 rounded-2xl bg-card p-6 focus:outline-none"
          >
            <h3 id="locked-modal-title" className="font-heading text-lg font-bold">
              {t("lockedGuideTitle")}
            </h3>
            <p className="text-base text-muted-foreground">
              {t(addAfterDraw ? "drawMadeBody" : "lockedGuideBody")}
            </p>
            <div className="flex flex-col gap-2 sm:flex-row">
              {addAfterDraw && (
                <button
                  type="button"
                  onClick={() => {
                    setLockedModalOpen(false);
                    setAddAfterDraw(null);
                    addAfterDraw();
                  }}
                  className="min-h-12 flex-1 rounded-lg bg-amber-600 px-4 text-base font-semibold text-white"
                >
                  {t("addAnyway")}
                </button>
              )}
              <Link
                href={`/work/events/${slug}?tab=brackets`}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-primary px-4 text-base font-semibold text-primary-foreground"
              >
                {t("openDrawsLink")}
              </Link>
              <button
                type="button"
                onClick={() => {
                  setLockedModalOpen(false);
                  setAddAfterDraw(null);
                }}
                className="min-h-12 flex-1 rounded-lg border border-border px-4 text-base font-semibold"
              >
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}
        </>
      )}
    </div>
  );
}
