"use client";

import {
  apiFetch,
  type AdminMemberProfile,
  type TalentNominationCounts,
  type TalentNominationListResponse,
  type TalentNominationPublishResponse,
  type TalentNominationReviewStatusEnum,
  type TalentNominationStaffItem,
  type TalentNominationStatusEnum,
} from "@moc-community/api-client";
import {
  Award,
  Check,
  EyeOff,
  Globe,
  ImageOff,
  Phone,
  Printer,
  RefreshCw,
  Search,
  X,
  ZoomIn,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Link } from "@/i18n/routing";
import { ceremonyPlace } from "@/lib/events/ceremony";
import { pick } from "@/lib/pick";
import { mediaPath } from "@/lib/site/shared";
import { cn } from "@/lib/utils";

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

function ProofImageBlob({
  src,
  alt,
  className,
  onError,
}: {
  src: string;
  alt: string;
  className?: string;
  onError?: () => void;
}) {
  const [blobUrl, setBlobUrl] = React.useState<string | null>(null);
  const [failed, setFailed] = React.useState(false);

  React.useEffect(() => {
    let active = true;
    let created: string | null = null;
    setFailed(false);
    setBlobUrl(null);

    fetch(src, { credentials: "include" })
      .then((res) => {
        if (!res.ok) throw new Error("proof_fetch_failed");
        return res.blob();
      })
      .then((blob) => {
        if (!active) return;
        created = URL.createObjectURL(blob);
        setBlobUrl(created);
      })
      .catch(() => {
        if (!active) return;
        setFailed(true);
        onError?.();
      });

    return () => {
      active = false;
      if (created) URL.revokeObjectURL(created);
    };
  }, [src, onError]);

  if (failed || !blobUrl) return null;
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={blobUrl} alt={alt} className={className} />;
}

/** Links a nominee to a member profile, so the honour shows on that member's own page too. */
function MemberLink({
  linkedName,
  changed,
  suggestedQuery,
  disabled,
  onChange,
}: {
  linkedName: string;
  changed: boolean;
  suggestedQuery: string;
  disabled: boolean;
  onChange: (member: { id: string; name: string } | null) => void;
}) {
  const t = useTranslations("nominationsInbox");
  const [open, setOpen] = React.useState(false);
  const [query, setQuery] = React.useState(suggestedQuery);
  const [searching, setSearching] = React.useState(false);
  const [results, setResults] = React.useState<AdminMemberProfile[] | null>(null);
  const [failed, setFailed] = React.useState(false);

  const search = async () => {
    const clean = query.trim();
    if (!clean || searching) return;
    setSearching(true);
    setFailed(false);
    const res = await apiFetch<AdminMemberProfile[]>(
      `/api/v1/admin/members/?q=${encodeURIComponent(clean)}`,
    ).catch(() => null);
    setSearching(false);
    if (res?.ok && res.data) setResults(res.data.slice(0, 10));
    else {
      setResults(null);
      setFailed(true);
    }
  };

  return (
    <div className="space-y-2 rounded-xl border border-border bg-background p-3.5 text-base">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <p className="font-semibold text-foreground">{t("linkedMemberLabel")}</p>
          <p className="break-words text-muted-foreground">{linkedName || t("linkedMemberNone")}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            disabled={disabled}
            aria-expanded={open}
            onClick={() => setOpen((prev) => !prev)}
            className="min-h-12 text-base"
          >
            <Search className="h-5 w-5 shrink-0" aria-hidden="true" />
            {linkedName ? t("changeMemberButton") : t("linkMemberButton")}
          </Button>
          {linkedName ? (
            <Button
              type="button"
              variant="outline"
              disabled={disabled}
              onClick={() => onChange(null)}
              className="min-h-12 text-base"
            >
              {t("removeMemberButton")}
            </Button>
          ) : null}
        </div>
      </div>
      {changed ? <p className="font-medium text-foreground">{t("memberSaveHint")}</p> : null}
      {open ? (
        <div className="space-y-2">
          <label className="block space-y-1">
            <span className="font-semibold text-foreground">{t("memberSearchLabel")}</span>
            <Input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key !== "Enter") return;
                e.preventDefault();
                void search();
              }}
              className="min-h-12 text-base"
            />
          </label>
          <Button
            type="button"
            disabled={disabled || searching || !query.trim()}
            onClick={() => void search()}
            className="min-h-12 text-base"
          >
            {searching ? t("memberSearching") : t("memberSearchButton")}
          </Button>
          {failed ? (
            <p role="alert" className="text-destructive">
              {t("memberSearchError")}
            </p>
          ) : null}
          {results?.length === 0 ? (
            <p className="text-muted-foreground">{t("memberSearchEmpty")}</p>
          ) : null}
          {(results ?? []).map((member) => (
            <div
              key={member.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-card p-3"
            >
              <div className="min-w-0 break-words">
                <p className="font-semibold text-foreground">{member.full_name}</p>
                <p className="text-muted-foreground">
                  {[member.father_or_spouse_name, member.village_unit, member.phone]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              </div>
              <Button
                type="button"
                disabled={disabled}
                onClick={() => {
                  onChange({ id: member.id, name: member.full_name });
                  setOpen(false);
                  setResults(null);
                }}
                className="min-h-12 text-base"
              >
                {t("chooseMemberButton")}
              </Button>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}

export function TalentNominationsPanel({
  festivalSlug,
  onCountsChange,
}: {
  festivalSlug: string;
  onCountsChange?: (counts: TalentNominationCounts) => void;
}) {
  const t = useTranslations("nominationsInbox");
  const locale = useLocale();

  const onCountsChangeRef = React.useRef(onCountsChange);
  React.useEffect(() => {
    onCountsChangeRef.current = onCountsChange;
  }, [onCountsChange]);

  const [statusFilter, setStatusFilter] =
    React.useState<TalentNominationStatusEnum>("PENDING");
  // All statuses are loaded, so a possible duplicate can be shown whatever its own status is.
  const [allItems, setAllItems] = React.useState<TalentNominationStaffItem[]>([]);
  const items = React.useMemo(
    () => allItems.filter((item) => item.status === statusFilter),
    [allItems, statusFilter],
  );
  const itemById = React.useMemo(
    () => new Map(allItems.map((item) => [item.id, item])),
    [allItems],
  );
  // A member picked here is saved with the next Shortlist, Approve or Reject (null: remove it).
  const [linkDrafts, setLinkDrafts] = React.useState<
    Record<string, { id: string; name: string } | null>
  >({});
  const [counts, setCounts] = React.useState<TalentNominationCounts>({
    pending: 0,
    shortlisted: 0,
    approved: 0,
    rejected: 0,
    published: 0,
  });
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const [reviewNotes, setReviewNotes] = React.useState<Record<string, string>>({});
  const [ceremonyOrders, setCeremonyOrders] = React.useState<Record<string, string>>({});
  const [busyId, setBusyId] = React.useState<string | null>(null);
  const [cardErrors, setCardErrors] = React.useState<Record<string, string>>({});
  const [brokenProofs, setBrokenProofs] = React.useState<Record<string, boolean>>({});
  const [zoomedProof, setZoomedProof] = React.useState<{
    src: string;
    refCode: string;
  } | null>(null);
  const lightboxRef = React.useRef<HTMLDivElement | null>(null);
  const triggerRef = React.useRef<HTMLButtonElement | null>(null);

  const loadNominations = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<TalentNominationListResponse>(
        `/api/v1/festivals/${encodeURIComponent(festivalSlug)}/talent-nominations/?status=ALL`,
      );
      if (!res.ok || !res.data) {
        setError(t("loadError"));
        return;
      }
      setAllItems(res.data.results);
      setCounts(res.data.counts);
      setBrokenProofs({});
      setReviewNotes((prev) => {
        const next = { ...prev };
        for (const item of res.data!.results) {
          if (next[item.id] === undefined) next[item.id] = item.review_note ?? "";
        }
        return next;
      });
      setCeremonyOrders((prev) => {
        const next = { ...prev };
        for (const item of res.data!.results) {
          if (next[item.id] === undefined) {
            next[item.id] = String(ceremonyPlace(item.ceremony_order) ?? "");
          }
        }
        return next;
      });
      onCountsChangeRef.current?.(res.data.counts);
    } catch {
      setError(t("loadError"));
    } finally {
      setLoading(false);
    }
  }, [festivalSlug, t]);

  React.useEffect(() => {
    void loadNominations();
  }, [loadNominations]);

  React.useEffect(() => {
    if (!zoomedProof) return;
    const prevFocused =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : triggerRef.current;
    const raf = window.requestAnimationFrame(() => {
      const target = lightboxRef.current;
      if (!target) return;
      const focusables = target.querySelectorAll<HTMLElement>(
        'button:not([disabled]), [tabindex]:not([tabindex="-1"])',
      );
      if (focusables.length > 0) focusables[0].focus();
      else target.focus();
    });
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setZoomedProof(null);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.cancelAnimationFrame(raf);
      window.removeEventListener("keydown", onKeyDown);
      if (prevFocused && prevFocused.isConnected) prevFocused.focus();
    };
  }, [zoomedProof]);

  const errorText = (body: Record<string, unknown> | null | undefined): string => {
    if (body?.code === "nomination_not_approved") return t("notApprovedError");
    if (body?.code === "member_not_found") return t("memberNotFoundError");
    return t("actionError");
  };

  const handleReview = async (
    item: TalentNominationStaffItem,
    nextStatus: TalentNominationReviewStatusEnum,
  ) => {
    if (busyId) return;
    setBusyId(item.id);
    setCardErrors((prev) => ({ ...prev, [item.id]: "" }));

    try {
      const note = (reviewNotes[item.id] ?? "").trim();
      const rawOrder = (ceremonyOrders[item.id] ?? "").trim();
      const body: Record<string, unknown> = {
        status: nextStatus,
        review_note: note,
      };
      // An emptied box takes the order away again (0 = not set).
      if (/^\d*$/.test(rawOrder)) body.ceremony_order = Number(rawOrder || 0);
      const link = linkDrafts[item.id];
      if (link !== undefined) body.linked_member_id = link?.id ?? null;
      const res = await apiFetch<TalentNominationStaffItem>(
        `/api/v1/talent-nominations/${encodeURIComponent(item.id)}/review/`,
        {
          method: "POST",
          body: JSON.stringify(body),
        },
      );
      if (!res.ok) {
        setCardErrors((prev) => ({
          ...prev,
          [item.id]: errorText(res.errorBody),
        }));
        return;
      }
      setLinkDrafts((prev) => {
        const next = { ...prev };
        delete next[item.id];
        return next;
      });
      await loadNominations();
    } catch {
      setCardErrors((prev) => ({ ...prev, [item.id]: t("actionError") }));
    } finally {
      setBusyId(null);
    }
  };

  const handlePublishToggle = async (
    item: TalentNominationStaffItem,
    action: "publish" | "unpublish",
  ) => {
    if (busyId) return;
    setBusyId(item.id);
    setCardErrors((prev) => ({ ...prev, [item.id]: "" }));

    try {
      const res = await apiFetch<TalentNominationPublishResponse>(
        `/api/v1/talent-nominations/${encodeURIComponent(item.id)}/${action}/`,
        { method: "POST" },
      );
      if (!res.ok) {
        setCardErrors((prev) => ({
          ...prev,
          [item.id]: errorText(res.errorBody),
        }));
        return;
      }
      await loadNominations();
    } catch {
      setCardErrors((prev) => ({ ...prev, [item.id]: t("actionError") }));
    } finally {
      setBusyId(null);
    }
  };

  const statusTabs: Array<{
    key: TalentNominationStatusEnum;
    label: string;
    count: number;
  }> = [
    { key: "PENDING", label: t("tabPending"), count: counts.pending },
    { key: "SHORTLISTED", label: t("tabShortlisted"), count: counts.shortlisted },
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

        <div className="flex flex-wrap gap-2">
          <Link
            href={`/work/events/${festivalSlug}/print-honors`}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-border bg-card px-4 text-base font-semibold text-foreground hover:border-primary"
          >
            <Printer className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("printCallingSheet")}
          </Link>
          <Button
            type="button"
            variant="outline"
            disabled={loading}
            onClick={() => void loadNominations()}
            className="min-h-12 text-base"
          >
            <RefreshCw
              className={cn("h-5 w-5", loading && "animate-spin")}
              aria-hidden="true"
            />
            {t("refresh")}
          </Button>
        </div>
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
            {t("noNominationsTitle")}
          </p>
          <p className="mt-1 text-base text-muted-foreground">
            {t("noNominationsBody")}
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((item) => {
            const isBusy = busyId === item.id;
            const cardError = cardErrors[item.id];
            const nomineeName = pick(locale, item.nominee_name, item.nominee_name_hi);
            const village = pick(locale, item.village_unit, item.village_unit_hi);
            const category = pick(locale, item.category_label, item.category_label_hi);
            const proofSrc = item.proof_image_url
              ? mediaPath(item.proof_image_url) || item.proof_image_url
              : "";
            const duplicates = (item.possible_duplicate_ids ?? [])
              .map((id) => itemById.get(id))
              .filter((other): other is TalentNominationStaffItem => Boolean(other));
            const hasDupes = (item.possible_duplicate_ids ?? []).length > 0;
            const linkDraft = linkDrafts[item.id];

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
                      {item.is_self_nomination ? (
                        <Badge variant="outline" className="text-base">
                          {t("selfBadge")}
                        </Badge>
                      ) : null}
                      {hasDupes ? (
                        <Badge
                          variant="preview"
                          className="text-base font-semibold"
                        >
                          {t("possibleDuplicateBadge")}
                        </Badge>
                      ) : null}
                      {item.status === "APPROVED" ? (
                        <Badge
                          variant={item.is_published_to_honors ? "sports" : "outline"}
                          className="text-base font-semibold"
                        >
                          {item.is_published_to_honors
                            ? t("publishedBadge")
                            : t("privateApprovedBadge")}
                        </Badge>
                      ) : null}
                    </div>
                    <h3 className="font-heading text-lg font-bold text-foreground">
                      {nomineeName}
                    </h3>
                    <p className="text-base text-muted-foreground">
                      {item.achievement_title}
                    </p>
                  </div>

                  <p className="text-base text-muted-foreground">
                    {formatDateTime(item.created_at, locale)}
                  </p>
                </div>

                <div className="grid gap-4 md:grid-cols-[220px_1fr]">
                  {/* Private proof image */}
                  {item.has_proof_image && proofSrc ? (
                    <div className="space-y-1.5">
                      <p className="text-base font-semibold text-foreground">
                        {t("proofHeading")}
                      </p>
                      {!brokenProofs[item.id] ? (
                        <button
                          type="button"
                          onClick={(e) => {
                            triggerRef.current = e.currentTarget;
                            setZoomedProof({
                              src: proofSrc,
                              refCode: item.reference_code,
                            });
                          }}
                          className="block min-h-12 w-full overflow-hidden rounded-xl border border-border bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                        >
                          <ProofImageBlob
                            src={proofSrc}
                            alt={t("proofHeading")}
                            className="h-44 w-full bg-background object-contain"
                            onError={() =>
                              setBrokenProofs((prev) => ({ ...prev, [item.id]: true }))
                            }
                          />
                          <span className="inline-flex min-h-12 w-full items-center justify-center gap-1.5 border-t border-border bg-secondary/70 px-3 text-base font-semibold text-foreground">
                            <ZoomIn className="h-4 w-4 shrink-0" aria-hidden="true" />
                            <span>{t("viewProof")}</span>
                          </span>
                        </button>
                      ) : (
                        <div className="flex h-36 flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-border bg-muted/40 p-3 text-center text-base text-muted-foreground">
                          <ImageOff className="h-5 w-5 shrink-0" aria-hidden="true" />
                          <span>{t("proofLoadError")}</span>
                        </div>
                      )}
                    </div>
                  ) : null}

                  <div className="min-w-0 space-y-2.5 text-base md:col-span-1">
                    <dl className="grid gap-2 rounded-xl border border-border bg-background p-3.5 sm:grid-cols-2">
                      {category ? (
                        <div>
                          <dt className="font-semibold text-muted-foreground">
                            {t("categoryLabel")}
                          </dt>
                          <dd className="text-foreground">{category}</dd>
                        </div>
                      ) : null}
                      {item.father_or_spouse_name ? (
                        <div>
                          <dt className="font-semibold text-muted-foreground">
                            {t("fatherSpouseLabel")}
                          </dt>
                          <dd className="text-foreground">{item.father_or_spouse_name}</dd>
                        </div>
                      ) : null}
                      {village ? (
                        <div>
                          <dt className="font-semibold text-muted-foreground">
                            {t("villageLabel")}
                          </dt>
                          <dd className="text-foreground">{village}</dd>
                        </div>
                      ) : null}
                      {item.nominee_phone ? (
                        <div>
                          <dt className="font-semibold text-muted-foreground">
                            {t("nomineePhoneLabel")}
                          </dt>
                          <dd className="flex items-center gap-1.5 tabular-nums text-foreground">
                            <Phone className="h-4 w-4 shrink-0" aria-hidden="true" />
                            {item.nominee_phone}
                          </dd>
                        </div>
                      ) : null}
                      {!item.is_self_nomination && (item.nominator_name || item.nominator_phone) ? (
                        <div className="sm:col-span-2">
                          <dt className="font-semibold text-muted-foreground">
                            {t("nominatorLabel")}
                          </dt>
                          <dd className="text-foreground">
                            {item.nominator_name}
                            {item.nominator_phone ? ` · ${item.nominator_phone}` : ""}
                          </dd>
                        </div>
                      ) : null}
                    </dl>

                    {item.achievement_summary ? (
                      <p className="whitespace-pre-wrap break-words rounded-xl border border-border bg-background p-3.5 text-foreground">
                        {item.achievement_summary}
                      </p>
                    ) : null}
                  </div>
                </div>

                {duplicates.length > 0 ? (
                  <div className="space-y-2 rounded-xl border border-amber-300 bg-amber-50/60 p-3.5 dark:border-amber-800 dark:bg-amber-950/30">
                    <p className="text-base font-bold text-foreground">{t("duplicatesHeading")}</p>
                    <div className="grid gap-2 sm:grid-cols-2">
                      {[item, ...duplicates].map((other) => (
                        <div
                          key={other.id}
                          className="min-w-0 space-y-0.5 break-words rounded-lg border border-border bg-card p-3 text-base"
                        >
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono font-bold">{other.reference_code}</span>
                            <Badge variant="outline" className="text-base">
                              {statusTabs.find((tab) => tab.key === other.status)?.label ??
                                other.status}
                            </Badge>
                          </div>
                          <p className="font-semibold">
                            {pick(locale, other.nominee_name, other.nominee_name_hi)}
                          </p>
                          <p className="text-muted-foreground">
                            {[pick(locale, other.village_unit, other.village_unit_hi), other.achievement_title]
                              .filter(Boolean)
                              .join(" · ")}
                          </p>
                          {other.id === item.id ? (
                            <p className="text-muted-foreground">{t("thisNomination")}</p>
                          ) : null}
                        </div>
                      ))}
                    </div>
                  </div>
                ) : null}

                {/* Staff review controls */}
                <div className="space-y-3 border-t border-border pt-4">
                  <div className="grid gap-3 sm:grid-cols-[160px_1fr]">
                    <label className="block space-y-1">
                      <span className="text-base font-semibold text-foreground">
                        {t("ceremonyOrderLabel")}
                      </span>
                      <Input
                        type="number"
                        inputMode="numeric"
                        min={0}
                        value={ceremonyOrders[item.id] ?? ""}
                        onChange={(e) =>
                          setCeremonyOrders((prev) => ({
                            ...prev,
                            [item.id]: e.target.value,
                          }))
                        }
                        className="min-h-12 text-base tabular-nums"
                      />
                    </label>
                    <label className="block space-y-1">
                      <span className="text-base font-semibold text-foreground">
                        {t("reviewNoteLabel")}
                      </span>
                      <Input
                        value={reviewNotes[item.id] ?? ""}
                        maxLength={300}
                        placeholder={t("reviewNotePlaceholder")}
                        onChange={(e) =>
                          setReviewNotes((prev) => ({
                            ...prev,
                            [item.id]: e.target.value,
                          }))
                        }
                        className="min-h-12 text-base"
                      />
                    </label>
                  </div>

                  <MemberLink
                    linkedName={
                      linkDraft !== undefined ? (linkDraft?.name ?? "") : item.linked_member_name
                    }
                    changed={linkDraft !== undefined}
                    suggestedQuery={item.nominee_name || item.nominee_name_hi}
                    disabled={isBusy}
                    onChange={(member) =>
                      setLinkDrafts((prev) => ({ ...prev, [item.id]: member }))
                    }
                  />

                  {item.status === "APPROVED" ? (
                    <p
                      role="status"
                      className={cn(
                        "rounded-xl border p-3 text-base font-semibold",
                        item.linked_member_id
                          ? "border-border bg-background"
                          : "border-amber-300 bg-amber-50/60 dark:border-amber-800 dark:bg-amber-950/30",
                      )}
                    >
                      {t(item.linked_member_id ? "feeFreed" : "feeNobodyFreed")}
                    </p>
                  ) : item.linked_member_id || linkDraft ? (
                    <p className="text-base text-muted-foreground">{t("feeOnApprove")}</p>
                  ) : null}

                  {cardError ? (
                    <div
                      role="alert"
                      className="rounded-xl border border-destructive/40 bg-destructive/10 p-3 text-base text-destructive"
                    >
                      {cardError}
                    </div>
                  ) : null}

                  <div className="flex flex-wrap gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      disabled={isBusy}
                      onClick={() => void handleReview(item, "SHORTLISTED")}
                      className="min-h-12 text-base"
                    >
                      <Award className="h-5 w-5 shrink-0" aria-hidden="true" />
                      {isBusy ? t("updating") : t("shortlistButton")}
                    </Button>
                    <Button
                      type="button"
                      disabled={isBusy}
                      onClick={() => void handleReview(item, "APPROVED")}
                      className="min-h-12 text-base"
                    >
                      <Check className="h-5 w-5 shrink-0" aria-hidden="true" />
                      {isBusy ? t("updating") : t("approveButton")}
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      disabled={isBusy}
                      onClick={() => void handleReview(item, "REJECTED")}
                      className="min-h-12 text-base"
                    >
                      <X className="h-5 w-5 shrink-0" aria-hidden="true" />
                      {isBusy ? t("updating") : t("rejectButton")}
                    </Button>

                    {item.status === "APPROVED" ? (
                      item.is_published_to_honors ? (
                        <Button
                          type="button"
                          variant="outline"
                          disabled={isBusy}
                          onClick={() => void handlePublishToggle(item, "unpublish")}
                          className="min-h-12 text-base sm:ml-auto"
                        >
                          <EyeOff className="h-5 w-5 shrink-0" aria-hidden="true" />
                          {t("unpublishButton")}
                        </Button>
                      ) : (
                        <Button
                          type="button"
                          variant="secondary"
                          disabled={isBusy}
                          onClick={() => void handlePublishToggle(item, "publish")}
                          className="min-h-12 text-base sm:ml-auto"
                        >
                          <Globe className="h-5 w-5 shrink-0" aria-hidden="true" />
                          {t("publishButton")}
                        </Button>
                      )
                    ) : null}
                  </div>

                  {item.reviewed_at ? (
                    <p className="text-base text-muted-foreground">
                      {t("reviewedBy", {
                        reviewer: item.reviewed_by_name || "—",
                        time: formatDateTime(item.reviewed_at, locale),
                      })}
                    </p>
                  ) : null}
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* Lightbox modal for private proof photo */}
      {zoomedProof ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={zoomedProof.refCode}
          onClick={() => setZoomedProof(null)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 p-4"
        >
          <div
            ref={lightboxRef}
            tabIndex={-1}
            onClick={(e) => e.stopPropagation()}
            className="flex max-h-[92vh] w-full max-w-4xl flex-col gap-3 rounded-2xl bg-card p-3 shadow-2xl focus:outline-none"
          >
            <div className="flex items-center justify-between gap-3">
              <span className="font-mono text-base font-bold text-foreground">
                {zoomedProof.refCode}
              </span>
              <Button
                type="button"
                variant="outline"
                onClick={() => setZoomedProof(null)}
                className="min-h-12 text-base"
              >
                <X className="h-5 w-5" aria-hidden="true" />
                {t("closeProof")}
              </Button>
            </div>
            <div className="overflow-auto rounded-xl bg-black/5">
              <ProofImageBlob
                src={zoomedProof.src}
                alt={t("proofHeading")}
                className="mx-auto max-h-[75vh] w-auto object-contain"
              />
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
