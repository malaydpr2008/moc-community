"use client";

import {
  Check,
  RefreshCw,
  Shield,
  Trophy,
  UserCheck,
  Users,
  X,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { dateInWords } from "@/lib/birth-date";
import { useReplyError } from "@/components/domain/events/use-reply-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  approveIdentityClaim,
  fetchFestivalIdentityClaims,
  rejectIdentityClaim,
  unlinkIdentityClaim,
  type ClaimActivity,
  type IdentityClaimProfileSnapshot,
  type IdentityClaimStaff,
} from "@/lib/events/sheet-api";
import { orOffline } from "@/lib/connection";
import { pick } from "@/lib/pick";
import { cn } from "@/lib/utils";

type IdentityClaimFilterStatus = "PENDING" | "APPROVED" | "REJECTED";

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

function ProfileComparisonCard({
  heading,
  icon,
  profile,
  activities,
  locale,
  t,
}: {
  heading: string;
  icon: React.ReactNode;
  profile: IdentityClaimProfileSnapshot;
  activities?: ClaimActivity[];
  locale: string;
  t: ReturnType<typeof useTranslations<"identityClaimsInbox">>;
}) {
  const rows: Array<{ label: string; value: string | null | undefined }> = [
    { label: t("fields.name"), value: profile.full_name },
    { label: t("fields.nameHi"), value: profile.full_name_hi },
    { label: t("fields.email"), value: profile.email },
    { label: t("fields.phone"), value: profile.phone },
    { label: t("fields.village"), value: profile.village_unit },
    { label: t("fields.villageHi"), value: profile.village_unit_hi },
    { label: t("fields.dob"), value: dateInWords(profile.date_of_birth, locale) },
    {
      label: t("fields.age"),
      value: profile.age != null ? String(profile.age) : null,
    },
    { label: t("fields.gender"), value: profile.gender },
    { label: t("fields.fatherSpouse"), value: profile.father_or_spouse_name },
    { label: t("fields.district"), value: profile.district },
  ].filter((row) => row.value != null && String(row.value).trim() !== "");

  return (
    <div className="space-y-3 rounded-xl border border-border bg-background p-4">
      <div className="flex items-center gap-2">
        {icon}
        <h4 className="font-heading text-base font-bold text-foreground">
          {heading}
        </h4>
      </div>

      <dl className="space-y-1.5 text-base">
        {rows.map((row) => (
          <div
            key={row.label}
            className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 border-b border-border/60 pb-1 last:border-b-0 last:pb-0"
          >
            <dt className="text-muted-foreground">{row.label}</dt>
            <dd className="break-words font-medium text-foreground">
              {row.value}
            </dd>
          </div>
        ))}
      </dl>

      {activities && activities.length > 0 ? (
        <div className="space-y-1.5 border-t border-border pt-2.5">
          <p className="flex items-center gap-1.5 text-base font-semibold text-muted-foreground">
            <Trophy className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{t("activitiesLabel")}</span>
          </p>
          <div className="flex flex-wrap gap-1.5">
            {activities.map((act) => {
              const actLabel = pick(
                locale,
                act.activity_name,
                act.activity_name_hi,
              );
              const catLabel = pick(
                locale,
                act.category_name,
                act.category_name_hi,
              );
              return (
                <Badge
                  key={act.registration_id}
                  variant="secondary"
                  className="text-base font-medium"
                >
                  {[actLabel, catLabel].filter(Boolean).join(" · ")}
                </Badge>
              );
            })}
          </div>
        </div>
      ) : null}
    </div>
  );
}

export function IdentityClaimsPanel({
  festivalSlug,
  onCountsChange,
}: {
  festivalSlug: string;
  onCountsChange?: (counts: {
    pending: number;
    approved: number;
    rejected: number;
  }) => void;
}) {
  const t = useTranslations("identityClaimsInbox");
  const replyError = useReplyError();
  const locale = useLocale();

  const onCountsChangeRef = React.useRef(onCountsChange);
  React.useEffect(() => {
    onCountsChangeRef.current = onCountsChange;
  }, [onCountsChange]);

  const [statusFilter, setStatusFilter] =
    React.useState<IdentityClaimFilterStatus>("PENDING");
  const [items, setItems] = React.useState<IdentityClaimStaff[]>([]);
  const [counts, setCounts] = React.useState({
    pending: 0,
    approved: 0,
    rejected: 0,
  });
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const [reviewNotes, setReviewNotes] = React.useState<Record<string, string>>({});
  const [busyId, setBusyId] = React.useState<string | null>(null);
  const [cardErrors, setCardErrors] = React.useState<Record<string, string>>({});

  const loadClaims = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await orOffline(
        fetchFestivalIdentityClaims(festivalSlug, { status: statusFilter }),
      );
      if (!res.ok || !res.data) {
        setError(replyError(res, t("loadError")));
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
  }, [festivalSlug, statusFilter, t, replyError]);

  React.useEffect(() => {
    void loadClaims();
  }, [loadClaims]);

  const handleDecision = async (
    item: IdentityClaimStaff,
    action: "approve" | "reject",
  ) => {
    if (busyId) return;
    setBusyId(item.id);
    setCardErrors((prev) => ({ ...prev, [item.id]: "" }));

    try {
      const note = (reviewNotes[item.id] ?? "").trim();
      const res = await orOffline(
        action === "approve"
          ? approveIdentityClaim(item.id, { review_note: note })
          : rejectIdentityClaim(item.id, { review_note: note }),
      );

      if (!res.ok) {
        const code = String(res.errorBody?.code ?? "");
        const message =
          code === "already_reviewed"
            ? t("alreadyReviewedError")
            : code === "already_claimed"
              ? t("alreadyClaimedError")
              : replyError(res, t("actionError"));
        setCardErrors((prev) => ({ ...prev, [item.id]: message }));
        return;
      }

      await loadClaims();
    } catch {
      setCardErrors((prev) => ({ ...prev, [item.id]: t("actionError") }));
    } finally {
      setBusyId(null);
    }
  };

  const removeLink = async (item: IdentityClaimStaff) => {
    if (busyId || !window.confirm(t("removeLinkAsk"))) return;
    setBusyId(item.id);
    const res = await orOffline(unlinkIdentityClaim(item.id));
    setBusyId(null);
    if (res.ok) await loadClaims();
    else setCardErrors((prev) => ({ ...prev, [item.id]: replyError(res, t("actionError")) }));
  };

  const statusTabs: Array<{
    key: IdentityClaimFilterStatus;
    label: string;
    count: number;
  }> = [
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
                  "rounded-full px-2 py-0.5 text-base font-bold",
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
          onClick={() => void loadClaims()}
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
          <div className="h-44 animate-pulse rounded-2xl border border-border bg-secondary/50" />
          <div className="h-44 animate-pulse rounded-2xl border border-border bg-secondary/50" />
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-border bg-card p-8 text-center">
          <p className="text-base font-semibold text-foreground">
            {t("noClaimsTitle")}
          </p>
          <p className="mt-1 text-base text-muted-foreground">
            {t("noClaimsBody")}
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((item) => {
            const isBusy = busyId === item.id;
            const cardError = cardErrors[item.id];
            const requesterName = pick(
              locale,
              item.requester_profile.full_name,
              item.requester_profile.full_name_hi,
            );
            const guestName = pick(
              locale,
              item.target_guest_profile.full_name,
              item.target_guest_profile.full_name_hi,
            );

            return (
              <article
                key={item.id}
                className="space-y-4 rounded-2xl border border-border bg-card p-5"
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
                      <Badge variant="secondary" className="text-base">
                        {t(item.relation === "CHILD" ? "relationChild" : "relationSelf")}
                      </Badge>
                      {item.auto_approved && (
                        <Badge variant="outline" className="text-base">
                          {t("autoApproved")}
                        </Badge>
                      )}
                    </div>
                    <p className="break-words text-base font-semibold text-foreground">
                      {requesterName} → {guestName}
                    </p>
                    <p className="text-base text-muted-foreground">
                      {formatDateTime(item.created_at, locale)}
                    </p>
                  </div>
                </div>

                {/* Side-by-side profile comparison */}
                <div className="grid gap-3 md:grid-cols-2">
                  <ProfileComparisonCard
                    heading={t("requesterHeading")}
                    icon={
                      <UserCheck
                        className="h-5 w-5 shrink-0 text-primary"
                        aria-hidden="true"
                      />
                    }
                    profile={item.requester_profile}
                    locale={locale}
                    t={t}
                  />
                  <ProfileComparisonCard
                    heading={t("guestHeading")}
                    icon={
                      <Users
                        className="h-5 w-5 shrink-0 text-amber-600"
                        aria-hidden="true"
                      />
                    }
                    profile={item.target_guest_profile}
                    activities={item.target_guest_profile.activities}
                    locale={locale}
                    t={t}
                  />
                </div>

                {item.verification_note ? (
                  <div className="space-y-1 rounded-xl border border-indigo-200 bg-indigo-50/70 p-3.5 dark:border-indigo-900 dark:bg-indigo-950/30">
                    <p className="flex items-center gap-1.5 text-base font-semibold text-indigo-950 dark:text-indigo-200">
                      <Shield className="h-4 w-4 shrink-0" aria-hidden="true" />
                      <span>{t("verificationNoteLabel")}</span>
                    </p>
                    <p className="whitespace-pre-wrap break-words text-base text-foreground">
                      {item.verification_note}
                    </p>
                  </div>
                ) : null}

                {item.status === "PENDING" ? (
                  <div className="space-y-3 border-t border-border pt-4">
                    <p className="text-base text-muted-foreground">
                      {t(item.relation === "CHILD" ? "childHint" : "autoRejectedHint")}
                    </p>
                    <label className="block space-y-1.5">
                      <span className="text-base font-semibold text-foreground">
                        {t("reviewNoteLabel")}
                      </span>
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
                        className="min-h-12 text-base"
                      />
                    </label>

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
                        disabled={isBusy}
                        onClick={() => void handleDecision(item, "approve")}
                        className="min-h-12 flex-1 text-base"
                      >
                        <Check className="h-5 w-5" aria-hidden="true" />
                        {isBusy ? t("approving") : t("approveButton")}
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        disabled={isBusy}
                        onClick={() => void handleDecision(item, "reject")}
                        className="min-h-12 flex-1 text-base"
                      >
                        <X className="h-5 w-5" aria-hidden="true" />
                        {isBusy ? t("rejecting") : t("rejectButton")}
                      </Button>
                    </div>
                  </div>
                ) : (
                  <div className="rounded-xl border border-border bg-secondary/30 p-3 text-base text-muted-foreground">
                    <p>
                      {t(item.auto_approved ? "reviewedBySite" : "reviewedBy", {
                        reviewer: item.reviewed_by_name || t("staffLabel"),
                        time: formatDateTime(item.reviewed_at, locale),
                      })}
                    </p>
                    {item.is_linked && (
                      <Button
                        type="button"
                        variant="outline"
                        disabled={isBusy}
                        onClick={() => void removeLink(item)}
                        className="mt-2 min-h-12 text-base"
                      >
                        {t("removeLink")}
                      </Button>
                    )}
                    {cardError ? (
                      <p role="alert" className="mt-2 text-destructive">
                        {cardError}
                      </p>
                    ) : null}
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
