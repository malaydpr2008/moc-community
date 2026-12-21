"use client";

import {
  CheckCircle2,
  ImagePlus,
  ShieldCheck,
  WifiOff,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { InfoTip } from "@/components/ui/info-tip";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import {
  compressReceiptImage,
  isAllowedReceiptImageType,
  MAX_RAW_RECEIPT_FILE_BYTES,
} from "@/lib/events/image-compress";
import {
  submitPaymentReceipt,
  type ParticipantSheetRow,
  type PaymentReceiptReceipt,
} from "@/lib/events/sheet-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

export function PaymentReceiptSheet({
  open,
  onClose,
  festivalSlug,
  initialRow,
  availableRows,
  isSignedIn,
  onSubmitted,
}: {
  open: boolean;
  onClose: () => void;
  festivalSlug: string;
  initialRow: ParticipantSheetRow | null;
  availableRows: ParticipantSheetRow[];
  isSignedIn: boolean;
  onSubmitted?: (receipt: PaymentReceiptReceipt) => void;
}) {
  const t = useTranslations("paymentReceipt");
  const locale = useLocale();
  const fileInputRef = React.useRef<HTMLInputElement | null>(null);

  const [selectedRegIds, setSelectedRegIds] = React.useState<string[]>([]);
  const [imageFile, setImageFile] = React.useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = React.useState<string | null>(null);
  const [compressing, setCompressing] = React.useState(false);

  const [amountText, setAmountText] = React.useState("");
  const [transactionNote, setTransactionNote] = React.useState("");
  const [submitterName, setSubmitterName] = React.useState("");
  const [submitterPhone, setSubmitterPhone] = React.useState("");

  const [isOffline, setIsOffline] = React.useState(false);
  const [submitting, setSubmitting] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [receipt, setReceipt] = React.useState<PaymentReceiptReceipt | null>(null);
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
    if (!open) return;
    setSelectedRegIds(initialRow ? [initialRow.registration_id] : []);
    setImageFile(null);
    setPreviewUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
    setCompressing(false);
    setAmountText("");
    setTransactionNote("");
    setSubmitterName("");
    setSubmitterPhone("");
    setError(null);
    setReceipt(null);
    setCopied(false);
    setSubmitting(false);
  }, [open, initialRow]);

  const selectableRows = React.useMemo(() => {
    const active = availableRows.filter(
      (r) => r.status === "REGISTERED" || r.status === "CHECKED_IN",
    );
    if (!initialRow) return active;
    const hasInitial = active.some(
      (r) => r.registration_id === initialRow.registration_id,
    );
    return hasInitial ? active : [initialRow, ...active];
  }, [availableRows, initialRow]);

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
      setImageFile(compressed);
      setPreviewUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return URL.createObjectURL(compressed);
      });
    } catch (err) {
      const code = err instanceof Error ? err.message : "";
      if (code === "file_too_large") {
        setError(t("fileSizeError"));
      } else if (code === "unsupported_image_type") {
        setError(t("fileTypeError"));
      } else {
        setError(t("compressError"));
      }
      event.target.value = "";
    } finally {
      setCompressing(false);
    }
  };

  const toggleRegistration = (regId: string) => {
    if (selectedRegIds.includes(regId)) {
      setSelectedRegIds((prev) => prev.filter((id) => id !== regId));
      setError((prev) => (prev === t("maxSelectionError") ? null : prev));
      return;
    }
    if (selectedRegIds.length >= 20) {
      setError(t("maxSelectionError"));
      return;
    }
    setSelectedRegIds((prev) => [...prev, regId]);
  };

  const handleSelectSameVillage = () => {
    if (!initialRow) return;
    const baseTokens = new Set(
      [initialRow.village_unit, initialRow.village_unit_hi]
        .filter(Boolean)
        .flatMap((v) => v.split(/[,/]/))
        .map((token) => token.trim().toLocaleLowerCase())
        .filter(Boolean),
    );
    if (baseTokens.size === 0) return;
    const matchedIds = selectableRows
      .filter((r) =>
        [r.village_unit, r.village_unit_hi]
          .filter(Boolean)
          .flatMap((v) => v.split(/[,/]/))
          .map((token) => token.trim().toLocaleLowerCase())
          .some((token) => baseTokens.has(token)),
      )
      .map((r) => r.registration_id);
    if (matchedIds.length > 0) {
      setSelectedRegIds(matchedIds.slice(0, 20));
      if (matchedIds.length > 20) {
        setError(t("maxSelectionError"));
      } else {
        setError((prev) => (prev === t("maxSelectionError") ? null : prev));
      }
    }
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

    if (!imageFile) {
      setError(t("imageRequiredError"));
      return;
    }
    if (selectedRegIds.length === 0) {
      setError(t("submitError"));
      return;
    }

    const formData = new FormData();
    formData.append("image", imageFile);
    formData.append("registration_ids", JSON.stringify(selectedRegIds));
    if (amountText.trim()) formData.append("amount_text", amountText.trim());
    if (transactionNote.trim()) {
      formData.append("transaction_note", transactionNote.trim());
    }
    if (!isSignedIn && submitterName.trim()) {
      formData.append("submitter_name", submitterName.trim());
    }
    if (!isSignedIn && submitterPhone.trim()) {
      formData.append("submitter_phone", submitterPhone.trim());
    }

    setSubmitting(true);
    try {
      const res = await submitPaymentReceipt(festivalSlug, formData);
      if (!res.ok || !res.data) {
        const code = String(res.errorBody?.code ?? "");
        if (res.status === 429) {
          setError(t("rateLimitError"));
        } else if (code === "invalid_submitter_phone") {
          setError(t("invalidPhoneError"));
        } else if (code === "image_required") {
          setError(t("imageRequiredError"));
        } else if (code === "file_too_large") {
          setError(t("fileSizeError"));
        } else if (code === "invalid_image") {
          setError(t("fileTypeError"));
        } else {
          setError(res.error || t("submitError"));
        }
        return;
      }
      setReceipt(res.data);
      onSubmitted?.(res.data);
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
          <SheetDescription className="text-base leading-relaxed">
            {t("description")}
          </SheetDescription>
        </SheetHeader>

        {receipt ? (
          <div className="mt-4 space-y-5 rounded-xl border border-emerald-200 bg-emerald-50 p-5 text-emerald-950 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-100">
            <div className="flex items-start gap-3">
              <CheckCircle2 className="mt-0.5 h-6 w-6 shrink-0 text-emerald-600 dark:text-emerald-400" />
              <div className="space-y-1">
                <h3 className="text-lg font-bold">{t("successTitle")}</h3>
                <p className="text-base leading-relaxed">{t("successBody")}</p>
              </div>
            </div>

            <div className="rounded-lg border border-emerald-300 bg-card p-4 text-center dark:border-emerald-700">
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
                onClick={onClose}
                className="min-h-12 flex-1 text-base"
              >
                {t("done")}
              </Button>
            </div>
          </div>
        ) : (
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

            <div className="flex items-start gap-2.5 rounded-xl border border-primary/25 bg-primary/5 p-3.5 text-base text-foreground">
              <ShieldCheck
                className="mt-0.5 h-5 w-5 shrink-0 text-primary"
                aria-hidden="true"
              />
              <span>{t("privacyNotice")}</span>
            </div>

            {/* Image picker */}
            <div className="space-y-3">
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
                      alt={t("previewAlt")}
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
                    {compressing ? t("compressing") : t("changeImage")}
                  </Button>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={compressing}
                  className="flex min-h-28 w-full flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-primary/40 bg-secondary/30 p-5 text-center text-base font-semibold text-foreground transition-colors hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <ImagePlus className="h-7 w-7 text-primary" aria-hidden="true" />
                  <span>{compressing ? t("compressing") : t("chooseImage")}</span>
                </button>
              )}
            </div>

            {/* Multi-member participant selection */}
            <div className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Label className="text-base">{t("familyMembersLabel")}</Label>
                {initialRow?.village_unit.trim() ||
                initialRow?.village_unit_hi?.trim() ? (
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={handleSelectSameVillage}
                    className="min-h-12 px-3 text-base text-primary"
                  >
                    {t("selectAllFamily")}
                  </Button>
                ) : null}
              </div>
              <p className="text-base text-muted-foreground">
                {t("familyMembersHint")}
              </p>
              <div className="max-h-52 space-y-2 overflow-y-auto rounded-xl border border-border bg-card p-2">
                {selectableRows.map((row) => {
                  const checked = selectedRegIds.includes(row.registration_id);
                  const playerLabel = pickField(locale, row, "player_name");
                  const categoryLabel = pickField(locale, row, "category_name");
                  const villageLabel = pickField(locale, row, "village_unit");
                  return (
                    <label
                      key={row.registration_id}
                      className={cn(
                        "flex min-h-12 cursor-pointer items-center gap-3 rounded-lg border px-3 py-2 text-base transition-colors",
                        checked
                          ? "border-primary bg-primary/10 text-foreground"
                          : "border-transparent hover:bg-secondary/50 text-foreground",
                      )}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleRegistration(row.registration_id)}
                        className="h-5 w-5 shrink-0 accent-primary"
                      />
                      <span className="min-w-0 flex-1 break-words">
                        <span className="font-semibold">{playerLabel}</span>
                        <span className="block text-base text-muted-foreground">
                          {[categoryLabel, villageLabel]
                            .filter(Boolean)
                            .join(" · ")}
                        </span>
                      </span>
                    </label>
                  );
                })}
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="receipt-amount" className="text-base">
                  {t("amountLabel")}
                </Label>
                <Input
                  id="receipt-amount"
                  value={amountText}
                  onChange={(e) => setAmountText(e.target.value)}
                  maxLength={40}
                  placeholder={t("amountPlaceholder")}
                  className="min-h-12 text-base"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="receipt-tx-note" className="text-base">
                  {t("transactionNoteLabel")}
                </Label>
                <Input
                  id="receipt-tx-note"
                  value={transactionNote}
                  onChange={(e) => setTransactionNote(e.target.value)}
                  maxLength={300}
                  placeholder={t("transactionNotePlaceholder")}
                  className="min-h-12 text-base"
                />
              </div>
            </div>

            {!isSignedIn ? (
              <div className="space-y-4 rounded-xl border border-border bg-secondary/30 p-4">
                <p className="text-base text-muted-foreground">
                  {t("guestInfoHint")}
                </p>
                <div className="space-y-2">
                  <Label htmlFor="receipt-submitter-name" className="text-base">
                    {t("submitterNameLabel")}
                  </Label>
                  <Input
                    id="receipt-submitter-name"
                    value={submitterName}
                    onChange={(e) => setSubmitterName(e.target.value)}
                    maxLength={150}
                    className="min-h-12 text-base"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="receipt-submitter-phone" className="text-base">
                    {t("submitterPhoneLabel")}
                  </Label>
                  <Input
                    id="receipt-submitter-phone"
                    type="tel"
                    inputMode="tel"
                    value={submitterPhone}
                    onChange={(e) => setSubmitterPhone(e.target.value)}
                    maxLength={20}
                    className="min-h-12 text-base"
                  />
                </div>
              </div>
            ) : null}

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
                disabled={
                  submitting ||
                  compressing ||
                  isOffline ||
                  !imageFile ||
                  selectedRegIds.length === 0
                }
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
        )}
      </SheetContent>
    </Sheet>
  );
}
