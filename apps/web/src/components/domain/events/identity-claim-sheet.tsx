"use client";

import { CheckCircle2, LogIn, UserCheck, WifiOff } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useReplyError } from "@/components/domain/events/use-reply-error";
import { Button } from "@/components/ui/button";
import { InfoTip } from "@/components/ui/info-tip";
import { Label } from "@/components/ui/label";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { Link, usePathname } from "@/i18n/routing";
import type { ClaimRelationEnum } from "@moc-community/api-client";
import {
  submitIdentityClaim,
  type IdentityClaimReceipt,
  type ParticipantSheetRow,
} from "@/lib/events/sheet-api";
import { orOffline } from "@/lib/connection";
import { pickField } from "@/lib/pick";

export function IdentityClaimSheet({
  open,
  onClose,
  festivalSlug,
  row,
  isSignedIn,
  onSubmitted,
}: {
  open: boolean;
  onClose: () => void;
  festivalSlug: string;
  row: ParticipantSheetRow | null;
  isSignedIn: boolean;
  onSubmitted?: (receipt: IdentityClaimReceipt, targetMemberId: string) => void;
}) {
  const t = useTranslations("identityClaim");
  const replyError = useReplyError();
  const locale = useLocale();
  const pathname = usePathname();

  const unclaimedMembers = React.useMemo(
    () =>
      (row?.members ?? []).filter(
        (m) =>
          Boolean(m.is_unclaimed_guest) &&
          !m.has_my_pending_claim &&
          Boolean(m.member_id),
      ),
    [row],
  );

  const [selectedMemberId, setSelectedMemberId] = React.useState("");
  const [relation, setRelation] = React.useState<ClaimRelationEnum | "">("");
  const [verificationNote, setVerificationNote] = React.useState("");
  const [isOffline, setIsOffline] = React.useState(false);
  const [submitting, setSubmitting] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [receipt, setReceipt] = React.useState<IdentityClaimReceipt | null>(null);
  const [copied, setCopied] = React.useState(false);

  React.useEffect(() => {
    if (typeof window === "undefined") return;
    const syncOnline = () => setIsOffline(!navigator.onLine);
    syncOnline();
    window.addEventListener("online", syncOnline);
    window.addEventListener("offline", syncOnline);
    return () => {
      window.removeEventListener("online", syncOnline);
      window.removeEventListener("offline", syncOnline);
    };
  }, []);

  React.useEffect(() => {
    if (!open || !row) return;
    setSelectedMemberId(unclaimedMembers[0]?.member_id ?? "");
    setRelation("");
    setVerificationNote("");
    setError(null);
    setReceipt(null);
    setCopied(false);
    setSubmitting(false);
  }, [open, row, unclaimedMembers]);

  const rawPath = pathname || `/events/${festivalSlug}`;
  const localizedPath =
    locale === "hi" && rawPath !== "/hi" && !rawPath.startsWith("/hi/")
      ? `/hi${rawPath}`
      : rawPath;
  const loginPrefix = locale === "hi" ? "/hi" : "";
  const loginHref = `${loginPrefix}/auth/login?next=${encodeURIComponent(localizedPath)}`;

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!row || submitting || !isSignedIn) return;
    setError(null);

    if (typeof navigator !== "undefined" && !navigator.onLine) {
      setIsOffline(true);
      setError(t("offlineNotice"));
      return;
    }

    if (!selectedMemberId) {
      setError(t("alreadyClaimedError"));
      return;
    }

    if (!relation) {
      setError(t("chooseRelation"));
      return;
    }

    setSubmitting(true);
    try {
      const res = await orOffline(
        submitIdentityClaim(festivalSlug, {
          target_member_id: selectedMemberId,
          relation,
          verification_note: verificationNote.trim(),
        }),
      );
      if (!res.ok || !res.data) {
        const code = String(res.errorBody?.code ?? "");
        if (code === "already_claimed") {
          setError(t("alreadyClaimedError"));
        } else if (code === "duplicate_pending_claim") {
          setError(t("duplicatePendingError"));
        } else if (code === "already_linked") {
          setError(t("alreadyLinkedError"));
        } else {
          setError(replyError(res, t("submitError")));
        }
        return;
      }
      setReceipt(res.data);
      onSubmitted?.(res.data, selectedMemberId);
    } catch {
      if (typeof navigator !== "undefined" && !navigator.onLine) {
        setIsOffline(true);
        setError(t("offlineNotice"));
      } else {
        setError(t("submitError"));
      }
    } finally {
      setSubmitting(false);
    }
  };

  const linked = receipt?.status === "APPROVED";

  const handleCopyCode = async () => {
    if (!receipt) return;
    try {
      await navigator.clipboard.writeText(receipt.reference_code);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  return (
    <Sheet
      open={open}
      onOpenChange={(nextOpen) => {
        if (!nextOpen) onClose();
      }}
    >
      <SheetContent className="w-full max-w-lg overflow-y-auto p-5 sm:max-w-lg sm:p-6">
        <SheetHeader className="pr-12">
          <div className="flex items-center gap-1">
            <SheetTitle className="text-xl font-bold">{t("title")}</SheetTitle>
            <InfoTip label={t("infoLabel")} title={t("infoTitle")}>
              <p>{t("infoBody")}</p>
            </InfoTip>
          </div>
          {row ? (
            <SheetDescription className="text-base leading-relaxed">
              {pickField(locale, row, "activity_name")} ·{" "}
              {pickField(locale, row, "category_name")} ·{" "}
              {pickField(locale, row, "player_name")}
            </SheetDescription>
          ) : null}
        </SheetHeader>

        {receipt ? (
          <div className="mt-4 space-y-5 rounded-xl border border-emerald-200 bg-emerald-50 p-5 text-emerald-950 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-100">
            <div className="flex items-start gap-3">
              <CheckCircle2 className="mt-0.5 h-6 w-6 shrink-0 text-emerald-600 dark:text-emerald-400" />
              <div className="space-y-1">
                <h3 className="text-lg font-bold">{t(linked ? "linkedTitle" : "successTitle")}</h3>
                <p className="text-base leading-relaxed">{t(linked ? "linkedBody" : "successBody")}</p>
              </div>
            </div>

            {!linked && (
              <div className="rounded-lg border border-emerald-300 bg-card p-4 text-center dark:border-emerald-700">
                <p className="text-base font-semibold text-muted-foreground">
                  {t("referenceLabel")}
                </p>
                <p className="mt-1 font-mono text-2xl font-bold tracking-wider text-foreground">
                  {receipt.reference_code}
                </p>
              </div>
            )}

            <div className="flex flex-col gap-3 sm:flex-row">
              {linked ? (
                <Button asChild variant="outline" className="min-h-12 flex-1 text-base">
                  <Link href="/me#my-invoices">{t("openInvoices")}</Link>
                </Button>
              ) : (
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => void handleCopyCode()}
                  className="min-h-12 flex-1 text-base"
                >
                  {copied ? t("copied") : t("copyCode")}
                </Button>
              )}
              <Button
                type="button"
                onClick={onClose}
                className="min-h-12 flex-1 text-base"
              >
                {t("done")}
              </Button>
            </div>
          </div>
        ) : !isSignedIn ? (
          <div className="mt-4 space-y-4 rounded-xl border border-border bg-secondary/40 p-5">
            <div className="flex items-start gap-3 text-base text-foreground">
              <UserCheck className="mt-0.5 h-6 w-6 shrink-0 text-primary" aria-hidden="true" />
              <p className="leading-relaxed">{t("signInToClaim")}</p>
            </div>
            <div className="flex flex-col gap-3 sm:flex-row-reverse">
              <Button asChild className="min-h-12 flex-1 text-base">
                <a href={loginHref}>
                  <LogIn className="h-5 w-5" aria-hidden="true" />
                  {t("signInButton")}
                </a>
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={onClose}
                className="min-h-12 text-base sm:w-32"
              >
                {t("cancel")}
              </Button>
            </div>
          </div>
        ) : row ? (
          <form onSubmit={handleSubmit} className="mt-3 space-y-5 pb-6">
            {isOffline ? (
              <div
                role="alert"
                className="flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-base text-amber-950 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-100"
              >
                <WifiOff className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
                <span>{t("offlineNotice")}</span>
              </div>
            ) : null}

            <div className="rounded-xl border border-border bg-secondary/40 p-4 text-base leading-relaxed text-foreground">
              {t("infoBody")}
            </div>

            {unclaimedMembers.length > 1 ? (
              <div className="space-y-2">
                <Label htmlFor="identity-claim-member" className="text-base">
                  {t("memberSelectLabel")}
                </Label>
                <select
                  id="identity-claim-member"
                  value={selectedMemberId}
                  onChange={(e) => setSelectedMemberId(e.target.value)}
                  className="flex min-h-12 w-full rounded-lg border border-input bg-background px-3 py-2 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {unclaimedMembers.map((member) => {
                    const name = pickField(locale, member, "display_name");
                    const village = pickField(locale, member, "village_unit");
                    return (
                      <option key={member.member_id} value={member.member_id ?? ""}>
                        {name}
                        {village ? ` (${village})` : ""}
                      </option>
                    );
                  })}
                </select>
              </div>
            ) : null}

            <fieldset className="space-y-2">
              <legend className="text-base font-medium">{t("relationLabel")}</legend>
              {(["SELF", "CHILD"] as const).map((value) => (
                <label
                  key={value}
                  className="flex min-h-12 cursor-pointer items-center gap-3 rounded-lg border border-border px-3 py-2 text-base has-[:checked]:border-primary has-[:checked]:bg-primary/5"
                >
                  <input
                    type="radio"
                    name="identity-claim-relation"
                    value={value}
                    checked={relation === value}
                    onChange={() => setRelation(value)}
                    className="h-6 w-6 shrink-0"
                  />
                  {t(value === "SELF" ? "relationSelf" : "relationChild")}
                </label>
              ))}
            </fieldset>

            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <Label htmlFor="identity-claim-note" className="text-base">
                  {t("verificationNoteLabel")}
                </Label>
                <span className="text-base text-muted-foreground">
                  {verificationNote.length}/500
                </span>
              </div>
              <Textarea
                id="identity-claim-note"
                value={verificationNote}
                onChange={(e) => setVerificationNote(e.target.value)}
                maxLength={500}
                placeholder={t("verificationNotePlaceholder")}
                className="min-h-24 text-base"
              />
              <p className="text-base text-muted-foreground">
                {t("verificationNoteHint")}
              </p>
            </div>

            {error ? (
              <div
                role="alert"
                className="rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-base font-medium text-destructive"
              >
                {error}
              </div>
            ) : null}

            <div className="flex flex-col gap-3 sm:flex-row-reverse">
              <Button
                type="submit"
                disabled={submitting || isOffline || !selectedMemberId}
                className="min-h-12 flex-1 text-base"
              >
                {submitting ? t("submitting") : t("submitButton")}
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={onClose}
                disabled={submitting}
                className="min-h-12 text-base sm:w-32"
              >
                {t("cancel")}
              </Button>
            </div>
          </form>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}
