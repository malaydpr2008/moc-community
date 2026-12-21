"use client";

import {
  AlertTriangle,
  ArrowRight,
  Check,
  Lock,
  RefreshCw,
  Shield,
  X,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  approveRegistrationEditSuggestion,
  fetchFestivalEditSuggestions,
  rejectRegistrationEditSuggestion,
  type EditSuggestionStaffItem,
  type EditSuggestionStatus,
} from "@/lib/events/sheet-api";
import { pick } from "@/lib/pick";
import { cn } from "@/lib/utils";

const PRIVATE_FIELDS = new Set([
  "phone",
  "date_of_birth",
  "approx_age",
  "gender",
  "father_or_spouse_name",
  "district",
]);

const FIELD_ORDER = [
  "full_name",
  "village_unit",
  "category_id",
  "partner_name",
  "withdraw",
  "phone",
  "date_of_birth",
  "approx_age",
  "gender",
  "father_or_spouse_name",
  "district",
] as const;

function formatDateTime(iso: string | null | undefined, locale: string): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(locale === "hi" ? "hi-IN" : "en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function displayDiffValue(
  value: unknown,
  boolYes: string,
  boolNo: string,
): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "boolean") return value ? boolYes : boolNo;
  const text = String(value).trim();
  return text || "—";
}

export function EditSuggestionsPanel({
  festivalSlug,
  canOverrideCap,
  onCountsChange,
}: {
  festivalSlug: string;
  canOverrideCap: boolean;
  onCountsChange?: (counts: {
    pending: number;
    approved: number;
    rejected: number;
  }) => void;
}) {
  const t = useTranslations("editSuggestionsInbox");
  const locale = useLocale();

  const onCountsChangeRef = React.useRef(onCountsChange);
  React.useEffect(() => {
    onCountsChangeRef.current = onCountsChange;
  }, [onCountsChange]);

  const [statusFilter, setStatusFilter] =
    React.useState<EditSuggestionStatus>("PENDING");
  const [items, setItems] = React.useState<EditSuggestionStaffItem[]>([]);
  const [counts, setCounts] = React.useState({
    pending: 0,
    approved: 0,
    rejected: 0,
  });
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const [reviewNotes, setReviewNotes] = React.useState<Record<string, string>>({});
  const [overrideCaps, setOverrideCaps] = React.useState<Record<string, boolean>>({});
  const [busyId, setBusyId] = React.useState<string | null>(null);
  const [cardErrors, setCardErrors] = React.useState<Record<string, string>>({});

  const loadSuggestions = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchFestivalEditSuggestions(festivalSlug, {
        status: statusFilter,
      });
      if (!res.ok || !res.data) {
        setError(res.error || t("loadError"));
        return;
      }
      setItems(res.data.results);
      setCounts(res.data.counts);
      onCountsChangeRef.current?.(res.data.counts);
    } catch {
      setError(t("loadError"));
    } finally {
      setLoading(false);
    }
  }, [festivalSlug, statusFilter, t]);

  React.useEffect(() => {
    void loadSuggestions();
  }, [loadSuggestions]);

  const getFieldLabel = (key: string): string => {
    switch (key) {
      case "full_name":
        return t("fieldFullName");
      case "village_unit":
        return t("fieldVillageUnit");
      case "category_id":
        return t("fieldCategory");
      case "partner_name":
        return t("fieldPartnerName");
      case "withdraw":
        return t("fieldWithdraw");
      case "phone":
        return t("fieldPhone");
      case "date_of_birth":
        return t("fieldDob");
      case "approx_age":
        return t("fieldApproxAge");
      case "gender":
        return t("fieldGender");
      case "father_or_spouse_name":
        return t("fieldFatherSpouse");
      case "district":
        return t("fieldDistrict");
      default:
        return key;
    }
  };

  const handleDecision = async (
    item: EditSuggestionStaffItem,
    action: "approve" | "reject",
  ) => {
    if (busyId) return;
    setBusyId(item.id);
    setCardErrors((prev) => ({ ...prev, [item.id]: "" }));

    try {
      const note = (reviewNotes[item.id] ?? "").trim();
      const res =
        action === "approve"
          ? await approveRegistrationEditSuggestion(item.id, {
              review_note: note,
              override_cap: canOverrideCap ? Boolean(overrideCaps[item.id]) : false,
            })
          : await rejectRegistrationEditSuggestion(item.id, {
              review_note: note,
            });

      if (!res.ok) {
        const code = String(res.errorBody?.code ?? "");
        const message =
          code === "category_locked_for_draw"
            ? t("lockedError")
            : code === "incompatible_entry_type"
              ? t("incompatibleCategoryError")
              : code === "already_registered_in_target"
                ? t("duplicateCategoryError")
                : code === "registration_not_active"
                  ? t("registrationNotActiveError")
                  : code === "target_member_missing" || code === "member_not_editable"
                    ? t("targetMemberMissingError")
                    : code === "entry_limit_exceeded"
                      ? t("entryLimitExceededError")
                      : code === "category_full"
                        ? t("categoryFullError")
                        : code === "already_reviewed"
                          ? t("alreadyReviewedError")
                          : code === "override_cap_forbidden"
                            ? t("overrideCapForbiddenError")
                            : res.error || t("actionError");
        setCardErrors((prev) => ({ ...prev, [item.id]: message }));
        return;
      }

      await loadSuggestions();
    } catch {
      setCardErrors((prev) => ({ ...prev, [item.id]: t("actionError") }));
    } finally {
      setBusyId(null);
    }
  };

  const statusTabs: Array<{ key: EditSuggestionStatus; label: string; count: number }> = [
    { key: "PENDING", label: t("tabPending"), count: counts.pending },
    { key: "APPROVED", label: t("tabApproved"), count: counts.approved },
    { key: "REJECTED", label: t("tabRejected"), count: counts.rejected },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div
          role="tablist"
          aria-label={t("statusTabsLabel")}
          className="flex flex-wrap gap-2"
        >
          {statusTabs.map((tab) => (
            <button
              key={tab.key}
              type="button"
              role="tab"
              aria-selected={statusFilter === tab.key}
              onClick={() => setStatusFilter(tab.key)}
              className={cn(
                "inline-flex min-h-12 items-center gap-2 rounded-xl border px-4 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                statusFilter === tab.key
                  ? "border-primary bg-primary text-primary-foreground"
                  : "border-border bg-card text-foreground hover:bg-secondary",
              )}
            >
              <span>{tab.label}</span>
              <span
                className={cn(
                  "rounded-full px-2 py-0.5 text-sm font-bold",
                  statusFilter === tab.key
                    ? "bg-primary-foreground/20 text-primary-foreground"
                    : "bg-secondary text-secondary-foreground",
                )}
              >
                {tab.count}
              </span>
            </button>
          ))}
        </div>

        <Button
          type="button"
          variant="outline"
          disabled={loading}
          onClick={() => void loadSuggestions()}
          className="min-h-12 text-base"
        >
          <RefreshCw
            className={cn("h-5 w-5", loading && "animate-spin")}
            aria-hidden="true"
          />
          {t("refresh")}
        </Button>
      </div>

      {error ? (
        <div
          role="alert"
          className="rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-base text-destructive"
        >
          {error}
        </div>
      ) : null}

      {loading ? (
        <div className="space-y-3">
          <div className="h-36 animate-pulse rounded-2xl border border-border bg-secondary/50" />
          <div className="h-36 animate-pulse rounded-2xl border border-border bg-secondary/50" />
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-border bg-card p-8 text-center">
          <p className="text-base font-semibold text-foreground">{t("emptyTitle")}</p>
          <p className="mt-1 text-base text-muted-foreground">{t("emptyBody")}</p>
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((item) => {
            const proposed = item.proposed_changes ?? {};
            const liveValues = item.current_live_values ?? item.before_snapshot ?? {};
            const diffKeys = [
              ...FIELD_ORDER.filter((key) =>
                Object.prototype.hasOwnProperty.call(proposed, key),
              ),
              ...Object.keys(proposed).filter(
                (key) => !(FIELD_ORDER as readonly string[]).includes(key),
              ),
            ];
            const moduleLabel = pick(
              locale,
              item.activity_name,
              item.activity_name_hi,
            );
            const categoryLabel = pick(
              locale,
              item.category_name,
              item.category_name_hi,
            );
            const targetCategoryLabel = pick(
              locale,
              item.target_category_name,
              item.target_category_name_hi,
            );
            const submitterLabel =
              item.submitted_by_member_name ||
              item.submitter_name ||
              t("anonymousSubmitter");
            const isBusy = busyId === item.id;
            const cardError = cardErrors[item.id];

            return (
              <article
                key={item.id}
                className="space-y-4 rounded-2xl border border-border bg-card p-5"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-base font-bold text-foreground">
                        {item.reference_code}
                      </span>
                      <Badge
                        variant={
                          item.status === "APPROVED"
                            ? "sports"
                            : item.status === "REJECTED"
                              ? "outline"
                              : "preview"
                        }
                        className="text-base"
                      >
                        {item.status === "APPROVED"
                          ? t("tabApproved")
                          : item.status === "REJECTED"
                            ? t("tabRejected")
                            : t("tabPending")}
                      </Badge>
                      {item.is_locked_for_draw ? (
                        <Badge variant="secondary" className="text-base">
                          <AlertTriangle className="h-4 w-4 text-amber-600" aria-hidden="true" />
                          {t("lockedWarningBadge")}
                        </Badge>
                      ) : null}
                    </div>
                    <p className="text-base font-semibold text-foreground">
                      {[
                        item.player_name || item.target_member_name,
                        moduleLabel,
                        categoryLabel,
                      ]
                        .filter(Boolean)
                        .join(" · ") || item.reference_code}
                    </p>
                    <p className="text-base text-muted-foreground">
                      {formatDateTime(item.created_at, locale)}
                    </p>
                  </div>

                  <div className="rounded-xl border border-border bg-secondary/40 px-3 py-2 text-base text-foreground">
                    <span className="font-semibold">{t("submittedByLabel")}:</span>{" "}
                    {submitterLabel}
                    {item.submitter_phone ? ` · ${item.submitter_phone}` : ""}
                  </div>
                </div>

                {/* Side-by-side Current -> Suggested diff */}
                {diffKeys.length > 0 ? (
                  <div className="space-y-2">
                    <p className="text-base font-bold text-muted-foreground">
                      {t("changesHeading")}
                    </p>
                    <div className="space-y-2">
                      {diffKeys.map((key) => {
                        const isPrivate = PRIVATE_FIELDS.has(key);
                        const beforeVal =
                          key === "category_id"
                            ? categoryLabel ||
                              displayDiffValue(
                                liveValues[key],
                                t("boolYes"),
                                t("boolNo"),
                              )
                            : displayDiffValue(
                                liveValues[key],
                                t("boolYes"),
                                t("boolNo"),
                              );
                        const afterVal =
                          key === "category_id"
                            ? targetCategoryLabel ||
                              displayDiffValue(
                                proposed[key],
                                t("boolYes"),
                                t("boolNo"),
                              )
                            : key === "withdraw"
                              ? proposed[key]
                                ? t("withdrawRequested")
                                : t("withdrawNo")
                              : displayDiffValue(
                                  proposed[key],
                                  t("boolYes"),
                                  t("boolNo"),
                                );

                        return (
                          <div
                            key={key}
                            className="flex flex-col gap-2 rounded-xl border border-border bg-background p-3 sm:flex-row sm:items-center sm:justify-between"
                          >
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="text-base font-semibold text-foreground">
                                {getFieldLabel(key)}
                              </span>
                              {isPrivate ? (
                                <Badge variant="cultural" className="text-base">
                                  <Shield className="h-4 w-4" aria-hidden="true" />
                                  {t("staffOnlyBadge")}
                                </Badge>
                              ) : null}
                            </div>
                            <div className="flex flex-wrap items-center gap-2 text-base">
                              <span className="rounded-lg bg-secondary px-2.5 py-1 text-muted-foreground line-through">
                                {beforeVal}
                              </span>
                              <ArrowRight
                                className="h-4 w-4 shrink-0 text-muted-foreground"
                                aria-hidden="true"
                              />
                              <span className="rounded-lg bg-primary/10 px-2.5 py-1 font-semibold text-foreground">
                                {afterVal}
                              </span>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                ) : null}

                {item.reason_note ? (
                  <div className="rounded-xl border border-border bg-secondary/30 p-3">
                    <p className="text-sm font-semibold text-muted-foreground">
                      {t("reasonLabel")}
                    </p>
                    <p className="mt-1 whitespace-pre-wrap break-words text-base text-foreground">
                      {item.reason_note}
                    </p>
                  </div>
                ) : null}

                {item.status === "PENDING" ? (
                  <div className="space-y-3 border-t border-border pt-4">
                    <Input
                      value={reviewNotes[item.id] ?? ""}
                      onChange={(e) =>
                        setReviewNotes((prev) => ({
                          ...prev,
                          [item.id]: e.target.value,
                        }))
                      }
                      maxLength={300}
                      placeholder={t("reviewNotePlaceholder")}
                      aria-label={t("reviewNotePlaceholder")}
                      className="min-h-12 text-base"
                    />

                    {canOverrideCap ? (
                      <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-xl border border-border bg-secondary/30 px-4 py-2 text-base text-foreground">
                        <input
                          type="checkbox"
                          checked={Boolean(overrideCaps[item.id])}
                          onChange={(e) =>
                            setOverrideCaps((prev) => ({
                              ...prev,
                              [item.id]: e.target.checked,
                            }))
                          }
                          className="h-5 w-5 rounded border-input accent-primary"
                        />
                        <span>{t("overrideCapLabel")}</span>
                      </label>
                    ) : null}

                    {item.is_locked_for_draw ? (
                      <div className="flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 p-3 text-base text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100">
                        <Lock className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
                        <span>{t("lockedWarningBody")}</span>
                      </div>
                    ) : null}

                    {cardError ? (
                      <div
                        role="alert"
                        className="rounded-xl border border-destructive/40 bg-destructive/10 p-3 text-base text-destructive"
                      >
                        {cardError}
                      </div>
                    ) : null}

                    <div className="flex flex-col gap-3 sm:flex-row">
                      <Button
                        type="button"
                        disabled={isBusy || item.is_locked_for_draw}
                        onClick={() => void handleDecision(item, "approve")}
                        className="min-h-12 flex-1 text-base"
                      >
                        <Check className="h-5 w-5" aria-hidden="true" />
                        {t("approveButton")}
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        disabled={isBusy}
                        onClick={() => void handleDecision(item, "reject")}
                        className="min-h-12 flex-1 text-base"
                      >
                        <X className="h-5 w-5" aria-hidden="true" />
                        {t("rejectButton")}
                      </Button>
                    </div>
                  </div>
                ) : (
                  <div className="rounded-xl border border-border bg-secondary/30 p-3 text-base text-muted-foreground">
                    <p>
                      {t("reviewedMeta", {
                        reviewer: item.reviewed_by_name || t("staffLabel"),
                        time: formatDateTime(item.reviewed_at, locale),
                      })}
                    </p>
                    {item.review_note ? (
                      <p className="mt-1 whitespace-pre-wrap break-words text-foreground">
                        {item.review_note}
                      </p>
                    ) : null}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
