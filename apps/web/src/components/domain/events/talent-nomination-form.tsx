"use client";

import {
  ArrowLeft,
  CheckCircle2,
  ImagePlus,
  ShieldCheck,
  WifiOff,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Link } from "@/i18n/routing";
import {
  compressReceiptImage,
  isAllowedReceiptImageType,
  MAX_RAW_RECEIPT_FILE_BYTES,
} from "@/lib/events/image-compress";
import {
  fetchNominationOptions,
  submitTalentNomination,
  type NominationOptionsResponse,
  type TalentNominationReceipt,
} from "@/lib/events/sheet-api";
import { pick } from "@/lib/pick";
import { cn } from "@/lib/utils";

export function TalentNominationForm({
  festivalSlug,
}: {
  festivalSlug: string;
}) {
  const t = useTranslations("talentNominations");
  const locale = useLocale();
  const fileInputRef = React.useRef<HTMLInputElement | null>(null);

  const [options, setOptions] = React.useState<NominationOptionsResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [loadError, setLoadError] = React.useState<string | null>(null);

  const [isSelf, setIsSelf] = React.useState(true);
  const [nomineeName, setNomineeName] = React.useState("");
  const [nomineeNameHi, setNomineeNameHi] = React.useState("");
  const [fatherOrSpouseName, setFatherOrSpouseName] = React.useState("");
  const [villageUnit, setVillageUnit] = React.useState("");
  const [villageUnitHi, setVillageUnitHi] = React.useState("");
  const [nomineePhone, setNomineePhone] = React.useState("");
  const [categorySlug, setCategorySlug] = React.useState("");
  const [achievementTitle, setAchievementTitle] = React.useState("");
  const [achievementSummary, setAchievementSummary] = React.useState("");
  const [nominatorName, setNominatorName] = React.useState("");
  const [nominatorPhone, setNominatorPhone] = React.useState("");

  const [proofFile, setProofFile] = React.useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = React.useState<string | null>(null);
  const [compressing, setCompressing] = React.useState(false);

  const [isOffline, setIsOffline] = React.useState(false);
  const [submitting, setSubmitting] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [receipt, setReceipt] = React.useState<TalentNominationReceipt | null>(null);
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
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  React.useEffect(() => {
    let active = true;
    setLoading(true);
    setLoadError(null);
    void fetchNominationOptions(festivalSlug)
      .then((res) => {
        if (!active) return;
        if (!res.ok || !res.data) {
          setLoadError(t("loadError"));
          return;
        }
        setOptions(res.data);
      })
      .catch(() => {
        if (active) setLoadError(t("loadError"));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [festivalSlug, t]);

  const handleFileChange = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const raw = event.target.files?.[0];
    if (!raw) return;
    setError(null);

    if (!isAllowedReceiptImageType(raw.type)) {
      setError(t("fileTypeError"));
      event.target.value = "";
      return;
    }
    if (raw.size > MAX_RAW_RECEIPT_FILE_BYTES) {
      setError(t("fileSizeError"));
      event.target.value = "";
      return;
    }

    setCompressing(true);
    try {
      const compressed = await compressReceiptImage(raw);
      setProofFile(compressed);
      setPreviewUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return URL.createObjectURL(compressed);
      });
    } catch (err) {
      const code = err instanceof Error ? err.message : "";
      setError(
        code === "file_too_large"
          ? t("fileSizeError")
          : code === "unsupported_image_type"
            ? t("fileTypeError")
            : t("compressError"),
      );
      event.target.value = "";
    } finally {
      setCompressing(false);
    }
  };

  const resetForm = () => {
    setNomineeName("");
    setNomineeNameHi("");
    setFatherOrSpouseName("");
    setVillageUnit("");
    setVillageUnitHi("");
    setNomineePhone("");
    setCategorySlug("");
    setAchievementTitle("");
    setAchievementSummary("");
    setNominatorName("");
    setNominatorPhone("");
    setProofFile(null);
    setPreviewUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
    setError(null);
    setReceipt(null);
    setCopied(false);
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (submitting || compressing) return;
    setError(null);

    if (typeof navigator !== "undefined" && !navigator.onLine) {
      setIsOffline(true);
      setError(t("offlineNotice"));
      return;
    }
    if (!nomineeName.trim()) {
      setError(t("requiredNameError"));
      return;
    }
    if (!achievementTitle.trim()) {
      setError(t("requiredTitleError"));
      return;
    }

    const formData = new FormData();
    formData.append("nominee_name", nomineeName.trim());
    if (nomineeNameHi.trim()) formData.append("nominee_name_hi", nomineeNameHi.trim());
    if (fatherOrSpouseName.trim()) {
      formData.append("father_or_spouse_name", fatherOrSpouseName.trim());
    }
    if (villageUnit.trim()) formData.append("village_unit", villageUnit.trim());
    if (villageUnitHi.trim()) formData.append("village_unit_hi", villageUnitHi.trim());
    if (nomineePhone.trim()) formData.append("nominee_phone", nomineePhone.trim());
    if (categorySlug) formData.append("category_slug", categorySlug);
    formData.append("achievement_title", achievementTitle.trim());
    if (achievementSummary.trim()) {
      formData.append("achievement_summary", achievementSummary.trim());
    }
    formData.append("is_self_nomination", isSelf ? "true" : "false");
    if (!isSelf && nominatorName.trim()) {
      formData.append("nominator_name", nominatorName.trim());
    }
    if (!isSelf && nominatorPhone.trim()) {
      formData.append("nominator_phone", nominatorPhone.trim());
    }
    if (proofFile) formData.append("proof_image", proofFile);

    setSubmitting(true);
    try {
      const res = await submitTalentNomination(festivalSlug, formData);
      if (!res.ok || !res.data) {
        const code = String(res.errorBody?.code ?? "");
        if (res.status === 429) setError(t("rateLimitError"));
        else if (code === "nominations_closed") setError(t("closedError"));
        else if (code === "invalid_phone") setError(t("invalidPhoneError"));
        else if (code === "file_too_large") setError(t("fileSizeError"));
        else if (code === "invalid_image") setError(t("fileTypeError"));
        else if (code === "invalid_category_slug") setError(t("categoryGoneError"));
        else setError(t("submitError"));
        return;
      }
      setReceipt(res.data);
    } catch {
      setError(
        typeof navigator !== "undefined" && !navigator.onLine
          ? t("offlineNotice")
          : t("submitError"),
      );
    } finally {
      setSubmitting(false);
    }
  };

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

  if (loading) {
    return (
      <div className="mx-auto max-w-2xl space-y-4">
        <div className="h-12 animate-pulse rounded-xl bg-secondary/50" />
        <div className="h-64 animate-pulse rounded-xl bg-secondary/40" />
      </div>
    );
  }

  if (loadError) {
    return (
      <div className="mx-auto max-w-2xl space-y-4 rounded-2xl border border-border bg-card p-6 text-base">
        <p className="text-foreground">{loadError}</p>
        <Button asChild variant="outline" className="min-h-12 text-base">
          <Link href={`/events/${encodeURIComponent(festivalSlug)}`}>
            <ArrowLeft className="h-5 w-5" aria-hidden="true" />
            {t("backToEvent")}
          </Link>
        </Button>
      </div>
    );
  }

  const instructionsText = options
    ? pick(locale, options.instructions, options.instructions_hi)
    : "";

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div className="space-y-2">
        <Link
          href={`/events/${encodeURIComponent(festivalSlug)}`}
          className="inline-flex min-h-12 items-center gap-1.5 text-base font-semibold text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          {t("backToEvent")}
        </Link>
        <h1 className="font-heading text-3xl font-extrabold text-foreground">
          {t("pageTitle")}
        </h1>
        <p className="text-base leading-relaxed text-muted-foreground">
          {t("pageSubtitle")}
        </p>
      </div>

      {!options || !options.nominations_open || options.is_closed ? (
        <div className="space-y-2 rounded-2xl border border-border bg-secondary/50 p-6 text-base text-foreground">
          <h2 className="text-xl font-bold">{t("closedTitle")}</h2>
          <p className="text-muted-foreground">{t("closedBody")}</p>
        </div>
      ) : receipt ? (
        <div className="space-y-5 rounded-2xl border border-emerald-200 bg-emerald-50 p-6 text-emerald-950 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-100">
          <div className="flex items-start gap-3">
            <CheckCircle2 className="mt-0.5 h-6 w-6 shrink-0 text-emerald-600" aria-hidden="true" />
            <div className="space-y-1">
              <h2 className="text-xl font-bold">{t("successTitle")}</h2>
              <p className="text-base leading-relaxed">{t("successBody")}</p>
            </div>
          </div>
          <div className="rounded-xl border border-emerald-300 bg-card p-4 text-center">
            <p className="text-base font-semibold text-muted-foreground">
              {t("referenceLabel")}
            </p>
            <p className="mt-1 font-mono text-2xl font-bold tracking-wider text-foreground">
              {receipt.reference_code}
            </p>
          </div>
          <div className="flex flex-col gap-3 sm:flex-row">
            <Button
              type="button"
              variant="outline"
              onClick={() => void handleCopyCode()}
              className="min-h-12 flex-1 text-base"
            >
              {copied ? t("copied") : t("copyCode")}
            </Button>
            <Button
              type="button"
              onClick={resetForm}
              className="min-h-12 flex-1 text-base"
            >
              {t("submitAnother")}
            </Button>
          </div>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-5">
          {isOffline ? (
            <div
              role="alert"
              className="flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-base text-amber-950"
            >
              <WifiOff className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              <span>{t("offlineNotice")}</span>
            </div>
          ) : null}

          {instructionsText ? (
            <div className="space-y-1 rounded-2xl border border-primary/25 bg-primary/5 p-4 text-base text-foreground">
              <p className="font-bold">{t("instructionsHeading")}</p>
              <p className="whitespace-pre-wrap break-words leading-relaxed">
                {instructionsText}
              </p>
            </div>
          ) : null}

          <div className="grid grid-cols-1 gap-2 rounded-xl border border-border bg-secondary p-1 sm:grid-cols-2">
            <button
              type="button"
              aria-pressed={isSelf}
              onClick={() => setIsSelf(true)}
              className={cn(
                "min-h-12 rounded-lg px-3 text-base font-semibold transition-colors",
                isSelf ? "bg-card text-foreground shadow-xs" : "text-muted-foreground",
              )}
            >
              {t("selfNominationLabel")}
            </button>
            <button
              type="button"
              aria-pressed={!isSelf}
              onClick={() => setIsSelf(false)}
              className={cn(
                "min-h-12 rounded-lg px-3 text-base font-semibold transition-colors",
                !isSelf ? "bg-card text-foreground shadow-xs" : "text-muted-foreground",
              )}
            >
              {t("thirdPartyNominationLabel")}
            </button>
          </div>

          <section className="space-y-4 rounded-2xl border border-border bg-card p-5">
            <h2 className="text-lg font-bold text-foreground">{t("nomineeSection")}</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="nom-name" className="text-base">{t("nomineeNameEn")}</Label>
                <Input
                  id="nom-name"
                  value={nomineeName}
                  onChange={(e) => setNomineeName(e.target.value)}
                  maxLength={150}
                  required
                  className="min-h-12 text-base"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="nom-name-hi" className="text-base">{t("nomineeNameHi")}</Label>
                <Input
                  id="nom-name-hi"
                  value={nomineeNameHi}
                  onChange={(e) => setNomineeNameHi(e.target.value)}
                  maxLength={150}
                  className="min-h-12 text-base"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="nom-father" className="text-base">{t("fatherOrSpouse")}</Label>
                <Input
                  id="nom-father"
                  value={fatherOrSpouseName}
                  onChange={(e) => setFatherOrSpouseName(e.target.value)}
                  maxLength={150}
                  className="min-h-12 text-base"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="nom-phone" className="text-base">{t("nomineePhone")}</Label>
                <Input
                  id="nom-phone"
                  type="tel"
                  inputMode="tel"
                  value={nomineePhone}
                  onChange={(e) => setNomineePhone(e.target.value)}
                  maxLength={20}
                  className="min-h-12 text-base"
                />
                <p className="text-base text-muted-foreground">{t("phonePrivateHint")}</p>
              </div>
              <div className="space-y-2">
                <Label htmlFor="nom-village" className="text-base">{t("villageUnitEn")}</Label>
                <Input
                  id="nom-village"
                  value={villageUnit}
                  onChange={(e) => setVillageUnit(e.target.value)}
                  maxLength={120}
                  className="min-h-12 text-base"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="nom-village-hi" className="text-base">{t("villageUnitHi")}</Label>
                <Input
                  id="nom-village-hi"
                  value={villageUnitHi}
                  onChange={(e) => setVillageUnitHi(e.target.value)}
                  maxLength={120}
                  className="min-h-12 text-base"
                />
              </div>
            </div>

            {options.categories.length > 0 ? (
              <div className="space-y-2">
                <Label htmlFor="nom-cat" className="text-base">{t("categoryLabel")}</Label>
                <select
                  id="nom-cat"
                  value={categorySlug}
                  onChange={(e) => setCategorySlug(e.target.value)}
                  className="flex min-h-12 w-full rounded-lg border border-input bg-background px-3 py-2 text-base text-foreground"
                >
                  <option value="">{t("categoryPlaceholder")}</option>
                  {options.categories.map((cat) => (
                    <option key={cat.slug} value={cat.slug}>
                      {pick(locale, cat.name, cat.name_hi)}
                    </option>
                  ))}
                </select>
              </div>
            ) : null}

            <div className="space-y-2">
              <Label htmlFor="nom-title" className="text-base">{t("achievementTitle")}</Label>
              <Input
                id="nom-title"
                value={achievementTitle}
                onChange={(e) => setAchievementTitle(e.target.value)}
                maxLength={160}
                required
                placeholder={t("achievementTitlePlaceholder")}
                className="min-h-12 text-base"
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="nom-summary" className="text-base">{t("achievementSummary")}</Label>
              <textarea
                id="nom-summary"
                rows={4}
                maxLength={1000}
                value={achievementSummary}
                onChange={(e) => setAchievementSummary(e.target.value)}
                placeholder={t("achievementSummaryPlaceholder")}
                className="flex w-full rounded-lg border border-input bg-background px-3 py-2 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              />
            </div>
          </section>

          {!isSelf ? (
            <section className="space-y-4 rounded-2xl border border-border bg-card p-5">
              <h2 className="text-lg font-bold text-foreground">{t("nominatorSection")}</h2>
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="nominator-name" className="text-base">{t("nominatorName")}</Label>
                  <Input
                    id="nominator-name"
                    value={nominatorName}
                    onChange={(e) => setNominatorName(e.target.value)}
                    maxLength={150}
                    className="min-h-12 text-base"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="nominator-phone" className="text-base">{t("nominatorPhone")}</Label>
                  <Input
                    id="nominator-phone"
                    type="tel"
                    inputMode="tel"
                    value={nominatorPhone}
                    onChange={(e) => setNominatorPhone(e.target.value)}
                    maxLength={20}
                    className="min-h-12 text-base"
                  />
                </div>
              </div>
            </section>
          ) : null}

          <section className="space-y-3 rounded-2xl border border-border bg-card p-5">
            <h2 className="text-lg font-bold text-foreground">{t("proofSection")}</h2>
            <div className="flex items-start gap-2 rounded-xl border border-primary/25 bg-primary/5 p-3 text-base text-foreground">
              <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
              <span>{t("proofPrivacyHint")}</span>
            </div>
            <input
              ref={fileInputRef}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={(e) => void handleFileChange(e)}
              className="sr-only"
            />
            {previewUrl ? (
              <div className="space-y-3">
                <div className="overflow-hidden rounded-xl border border-border bg-secondary/30 p-2">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={previewUrl}
                    alt={t("proofPreviewAlt")}
                    className="mx-auto max-h-64 w-auto rounded-lg object-contain"
                  />
                </div>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={compressing}
                  className="min-h-12 w-full text-base"
                >
                  <ImagePlus className="h-5 w-5" aria-hidden="true" />
                  {compressing ? t("compressingProof") : t("changeProof")}
                </Button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={compressing}
                className="flex min-h-24 w-full flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-primary/40 bg-secondary/30 p-4 text-center text-base font-semibold text-foreground hover:bg-secondary"
              >
                <ImagePlus className="h-6 w-6 text-primary" aria-hidden="true" />
                <span>{compressing ? t("compressingProof") : t("chooseProof")}</span>
              </button>
            )}
          </section>

          {error ? (
            <div
              role="alert"
              className="rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-base font-medium text-destructive"
            >
              {error}
            </div>
          ) : null}

          <Button
            type="submit"
            disabled={submitting || compressing || isOffline}
            className="min-h-12 w-full text-base font-semibold"
          >
            {submitting ? t("submitting") : t("submitButton")}
          </Button>
        </form>
      )}
    </div>
  );
}
