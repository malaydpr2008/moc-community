"use client";

import type { EventPerson } from "@moc-community/api-client";
import {
  AlertTriangle,
  ArrowRight,
  Check,
  Handshake,
  Lock,
  Shield,
  UserCheck,
  UserPlus,
  Users,
  X,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { PartnerSheet } from "@/components/domain/events/partner-sheet";
import { useReplyError } from "@/components/domain/events/use-reply-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  approveRegistrationEditSuggestion,
  fetchFestivalEditSuggestions,
  rejectRegistrationEditSuggestion,
  type EditSuggestionStaffItem,
} from "@/lib/events/sheet-api";
import { orOffline } from "@/lib/connection";
import { fetchPeople } from "@/lib/events/people-api";
import { groupFromPeople, partnerAsked } from "@/lib/events/partner";
import { pick, pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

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
  "full_name_hi",
  "village_unit",
  "village_unit_hi",
  "category_id",
  "partner_registration_id",
  "partner_name",
  "needs_partner",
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
  status,
  quiet = false,
  onShown,
}: {
  festivalSlug: string;
  canOverrideCap: boolean;
  onCountsChange?: (counts: {
    pending: number;
    approved: number;
    rejected: number;
  }) => void;
  /** The list of all requests chooses the state (spec 039). */
  status: "PENDING" | "APPROVED" | "REJECTED";
  /** Among other requests: without words about an empty list. */
  quiet?: boolean;
  onShown?: (count: number) => void;
}) {
  const t = useTranslations("editSuggestionsInbox");
  const replyError = useReplyError();
  const locale = useLocale();

  const onCountsChangeRef = React.useRef(onCountsChange);
  React.useEffect(() => {
    onCountsChangeRef.current = onCountsChange;
  }, [onCountsChange]);

  const statusFilter = status;
  const [items, setItems] = React.useState<EditSuggestionStaffItem[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const [reviewNotes, setReviewNotes] = React.useState<Record<string, string>>({});
  const [overrideCaps, setOverrideCaps] = React.useState<Record<string, boolean>>({});
  const [busyId, setBusyId] = React.useState<string | null>(null);
  const [cardErrors, setCardErrors] = React.useState<Record<string, string>>({});

  /** The request whose pair is being made, with everybody of the event. */
  const [pairing, setPairing] = React.useState<{ item: EditSuggestionStaffItem; people: readonly EventPerson[] } | null>(null);
  const [saved, setSaved] = React.useState("");

  const loadSuggestions = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await orOffline(
        fetchFestivalEditSuggestions(festivalSlug, { status: statusFilter }),
      );
      if (!res.ok || !res.data) {
        setError(replyError(res, t("loadError")));
        return;
      }
      setItems(res.data.results);
      onCountsChangeRef.current?.(res.data.counts);
    } catch {
      setError(t("loadError"));
    } finally {
      setLoading(false);
    }
  }, [festivalSlug, statusFilter, t, replyError]);

  React.useEffect(() => {
    void loadSuggestions();
  }, [loadSuggestions]);

  const getFieldLabel = (key: string): string => {
    switch (key) {
      case "full_name":
        return t("fieldFullName");
      case "full_name_hi":
        return t("fieldFullNameHi");
      case "village_unit":
        return t("fieldVillageUnit");
      case "village_unit_hi":
        return t("fieldVillageUnitHi");
      case "category_id":
        return t("fieldCategory");
      case "partner_registration_id":
        return t("fieldPartnerRegistration");
      case "partner_name":
        return t("fieldPartnerName");
      case "needs_partner":
        return t("fieldNeedsPartner");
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
      const res = await orOffline(
        action === "approve"
          ? approveRegistrationEditSuggestion(item.id, {
              review_note: note,
              override_cap: canOverrideCap ? Boolean(overrideCaps[item.id]) : false,
            })
          : rejectRegistrationEditSuggestion(item.id, {
              review_note: note,
            }),
      );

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
                      : code === "partner_no_longer_available"
                        ? t("partnerNoLongerAvailableError")
                        : replyError(res, t("actionError"));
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

  const choosePartner = async (item: EditSuggestionStaffItem) => {
    if (busyId) return;
    setBusyId(item.id);
    setSaved("");
    setCardErrors((prev) => ({ ...prev, [item.id]: "" }));
    const res = await orOffline(fetchPeople(festivalSlug));
    setBusyId(null);
    if (res.ok && res.data) setPairing({ item, people: res.data.people });
    else setCardErrors((prev) => ({ ...prev, [item.id]: replyError(res, t("loadError")) }));
  };
  const pairingFor = pairing && partnerAsked(pairing.item);
  const pairingGroup = pairing && groupFromPeople(pairing.people, pairing.item.category_id, pairing.item.target_member_id ?? "");

  const onShownRef = React.useRef(onShown);
  React.useEffect(() => {
    onShownRef.current = onShown;
  }, [onShown]);
  React.useEffect(() => {
    if (!loading) onShownRef.current?.(items.length);
  }, [loading, items.length]);


  if (quiet && !error && !saved && items.length === 0) return null;

  return (
    <div className="space-y-4">
      {saved && (
        <p role="status" className="break-words rounded-xl border border-emerald-300 bg-emerald-50 p-4 text-base text-emerald-950 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-100">
          {saved}
        </p>
      )}
      {pairing && pairingFor && pairingGroup && (
        <PartnerSheet
          key={pairing.item.id}
          groupId={pairing.item.category_id}
          groupName={[pick(locale, pairing.item.activity_name, pairing.item.activity_name_hi), pick(locale, pairing.item.category_name, pairing.item.category_name_hi)].filter(Boolean).join(" · ")}
          entryId={pairingFor.entry}
          name={pick(locale, pairing.item.player_name, pairing.item.player_name_hi)}
          looking={pairingGroup.looking
            .filter((l) => l.entry !== pairingFor.entry)
            .map((l) => ({ entry: l.entry, person: l.person, name: pickField(locale, l, "name"), otherName: locale === "hi" ? l.name : l.name_hi, village: l.village_unit }))}
          inGroup={pairingGroup.inGroup}
          wish={pairingFor.wish}
          suggestionId={pairing.item.id}
          onClose={() => {
            setPairing(null);
            // Somebody else may have paired them meanwhile.
            void loadSuggestions();
          }}
          onSaved={(pair) => {
            setPairing(null);
            setSaved(t("pairSaved", { pair }));
            void loadSuggestions();
          }}
        />
      )}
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
          <LoadingBox className="h-36 rounded-2xl border border-border bg-secondary/50" />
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
            const playerLabel = pick(
              locale,
              item.player_name,
              item.player_name_hi,
            );
            const partnerSummary = item.partner_target_summary;
            const partnerTargetLabel = partnerSummary
              ? [
                  pick(
                    locale,
                    partnerSummary.player_name,
                    partnerSummary.player_name_hi,
                  ),
                  pick(
                    locale,
                    partnerSummary.village_unit,
                    partnerSummary.village_unit_hi,
                  ),
                ]
                  .filter(Boolean)
                  .join(" · ")
              : "";
            const isWithdrawRequest = Boolean(proposed.withdraw);
            const submitterLabel =
              item.submitted_by_member_name ||
              item.submitter_name ||
              t("anonymousSubmitterLabel");
            const isBusy = busyId === item.id;
            const cardError = cardErrors[item.id];
            const partner = partnerAsked(item);

            return (
              <article
                key={item.id}
                className={cn(
                  "space-y-4 rounded-2xl border bg-card p-5",
                  item.is_mutual_partner_match
                    ? "border-emerald-400 ring-1 ring-emerald-400/50 dark:border-emerald-700"
                    : "border-border",
                )}
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0 space-y-1">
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
                      {item.is_mutual_partner_match ? (
                        <Badge
                          variant="default"
                          className="bg-emerald-600 text-base font-bold text-white hover:bg-emerald-600 dark:bg-emerald-700"
                        >
                          <Handshake className="h-4 w-4" aria-hidden="true" />
                          {t("mutualMatchBadge")}
                        </Badge>
                      ) : null}
                      {item.is_locked_for_draw ? (
                        <Badge variant="secondary" className="text-base">
                          <AlertTriangle className="h-4 w-4 text-amber-600" aria-hidden="true" />
                          {t("lockedWarningBadge")}
                        </Badge>
                      ) : null}
                    </div>
                    <p className="break-words text-base font-semibold text-foreground">
                      {[
                        playerLabel || item.target_member_name,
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
                    <span className="font-semibold">
                      {isWithdrawRequest
                        ? t("withdrawalRequesterLabel")
                        : t("submittedByLabel")}
                      :
                    </span>{" "}
                    {submitterLabel}
                    {item.submitter_phone ? ` · ${item.submitter_phone}` : ""}
                  </div>
                </div>

                {item.is_mutual_partner_match ? (
                  <div className="flex items-start gap-2 rounded-xl border border-emerald-300 bg-emerald-50/80 p-3 text-base text-emerald-950 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-100">
                    <Handshake className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
                    <span>{t("mutualMatchHint")}</span>
                  </div>
                ) : null}

                {isWithdrawRequest ? (
                  <div className="flex flex-wrap items-center gap-2 rounded-xl border border-amber-300 bg-amber-50/70 p-3 text-base text-amber-950 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-100">
                    <Badge
                      variant={item.is_self_request ? "sports" : "outline"}
                      className="text-base"
                    >
                      {item.is_self_request ? (
                        <UserCheck className="h-4 w-4" aria-hidden="true" />
                      ) : (
                        <Users className="h-4 w-4" aria-hidden="true" />
                      )}
                      {item.is_self_request
                        ? t("selfRequestBadge")
                        : t("onBehalfRequestBadge")}
                    </Badge>
                  </div>
                ) : null}

                {partnerTargetLabel ? (
                  <div className="rounded-xl border border-primary/30 bg-primary/5 p-3 text-base text-foreground">
                    <span className="font-semibold">{t("partnerTargetLabel")}:</span>{" "}
                    <span className="break-words">{partnerTargetLabel}</span>
                  </div>
                ) : null}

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
                            : key === "partner_registration_id"
                              ? partnerTargetLabel ||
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

                    {canOverrideCap && !partner?.only ? (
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

                    {partner && <p className="text-base text-muted-foreground">{t(partner.only ? "partnerHint" : "partnerHintMore")}</p>}
                    <div className="flex flex-col gap-3 sm:flex-row">
                      {partner && (
                        <Button
                          type="button"
                          disabled={isBusy}
                          onClick={() => void choosePartner(item)}
                          className="h-auto min-h-12 flex-1 whitespace-normal bg-foreground text-base font-bold text-background hover:bg-foreground hover:opacity-90"
                        >
                          <UserPlus className="h-5 w-5 shrink-0" aria-hidden="true" />
                          {t("choosePartner")}
                        </Button>
                      )}
                      {!partner?.only && <Button
                        type="button"
                        disabled={isBusy || item.is_locked_for_draw}
                        onClick={() => void handleDecision(item, "approve")}
                        className="min-h-12 flex-1 bg-foreground text-base font-bold text-background hover:bg-foreground hover:opacity-90"
                      >
                        <Check className="h-5 w-5" aria-hidden="true" />
                        {t("approveButton")}
                      </Button>}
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
