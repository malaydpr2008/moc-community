"use client";

import {
  CheckCircle2,
  ImagePlus,
  ShieldCheck,
  WifiOff,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Badge } from "@/components/ui/badge";
import { useReplyError } from "@/components/domain/events/use-reply-error";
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
  computeExpectedFeeForRows,
  ownPaymentMark,
  payablePeople,
  personId,
  receiptEntryPeople,
  type LeftOutPeople,
  type OwnPaymentStatuses,
} from "@/lib/events/receipt-rows";
import {
  submitPaymentReceipt,
  type FeeBillingBasisEnum,
  type ParticipantSheetRow,
  type PaymentReceiptReceipt,
} from "@/lib/events/sheet-api";
import { orOffline } from "@/lib/connection";
import { pick, pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const NO_STATUSES: OwnPaymentStatuses = {};

export function PaymentReceiptSheet({
  open,
  onClose,
  festivalSlug,
  initialRow,
  availableRows,
  isSignedIn,
  festivalBillingBasis = "PER_ACTIVITY",
  feeInstructions = "",
  feeInstructionsHi = "",
  ownStatuses = NO_STATUSES,
  onSubmitted,
}: {
  open: boolean;
  onClose: () => void;
  festivalSlug: string;
  initialRow: ParticipantSheetRow | null;
  availableRows: ParticipantSheetRow[];
  isSignedIn: boolean;
  festivalBillingBasis?: FeeBillingBasisEnum;
  feeInstructions?: string;
  feeInstructionsHi?: string;
  /** The signed-in member's own payment status by entry; other people's is never passed here. */
  ownStatuses?: OwnPaymentStatuses;
  onSubmitted?: (receipt: PaymentReceiptReceipt) => void;
}) {
  const t = useTranslations("paymentReceipt");
  const replyError = useReplyError();
  const locale = useLocale();
  const fileInputRef = React.useRef<HTMLInputElement | null>(null);

  const [selectedRegIds, setSelectedRegIds] = React.useState<string[]>([]);
  const [leftOut, setLeftOut] = React.useState<LeftOutPeople>({});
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

  const hasPaidActivities = React.useMemo(
    () => selectableRows.some((r) => (r.entry_fee_amount ?? 0) > 0),
    [selectableRows],
  );

  const isRowDisabled = React.useCallback(
    (row: ParticipantSheetRow): boolean => {
      if (hasPaidActivities && (row.entry_fee_amount ?? 0) <= 0) {
        return true;
      }
      if (row.staff_fields?.payment_status === "VERIFIED") {
        return true;
      }
      return ownPaymentMark(row, ownStatuses) === "PAID";
    },
    [hasPaidActivities, ownStatuses],
  );

  /** Entries the "select" buttons may tick: nothing already paid or waiting for review. */
  const isAutoSelectable = React.useCallback(
    (row: ParticipantSheetRow): boolean =>
      !isRowDisabled(row) && ownPaymentMark(row, ownStatuses) === null,
    [isRowDisabled, ownStatuses],
  );
  // Read when the sheet opens only: a status that arrives later must not clear the form.
  const isAutoSelectableRef = React.useRef(isAutoSelectable);
  React.useEffect(() => {
    isAutoSelectableRef.current = isAutoSelectable;
  }, [isAutoSelectable]);

  const feeInstructionsText = pick(locale, feeInstructions, feeInstructionsHi);

  React.useEffect(() => {
    if (!open) return;
    const initialSelectable =
      initialRow && isAutoSelectableRef.current(initialRow)
        ? [initialRow.registration_id]
        : [];
    setSelectedRegIds(initialSelectable);
    setLeftOut({});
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

  const selectedRows = React.useMemo(
    () =>
      selectableRows.filter(
        (r) => selectedRegIds.includes(r.registration_id) && !isRowDisabled(r),
      ),
    [selectableRows, selectedRegIds, isRowDisabled],
  );

  const expectedSummary = React.useMemo(
    () => computeExpectedFeeForRows(selectedRows, festivalBillingBasis, ownStatuses, leftOut),
    [selectedRows, festivalBillingBasis, ownStatuses, leftOut],
  );

  const usesPerTeamBasis = React.useMemo(
    () =>
      selectedRows.some(
        (r) => (r.effective_fee_billing_basis ?? festivalBillingBasis) === "PER_TEAM",
      ),
    [selectedRows, festivalBillingBasis],
  );

  const usesPerEntryBasis = React.useMemo(
    () =>
      selectedRows.some(
        (r) =>
          (r.effective_fee_billing_basis ?? festivalBillingBasis) ===
          "PER_ENTRY",
      ) ||
      (selectedRows.length === 0 && festivalBillingBasis === "PER_ENTRY"),
    [selectedRows, festivalBillingBasis],
  );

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
    const target = selectableRows.find((r) => r.registration_id === regId);
    if (target && isRowDisabled(target) && !selectedRegIds.includes(regId)) {
      return;
    }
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
    setError((prev) => (prev === t("noPayableEntriesError") ? null : prev));
  };

  /** Tick or untick one person of a pair or team; at least one always stays ticked. */
  const togglePerson = (row: ParticipantSheetRow, id: string) => {
    setLeftOut((prev) => {
      const out = prev[row.registration_id] ?? [];
      if (out.includes(id)) {
        return { ...prev, [row.registration_id]: out.filter((x) => x !== id) };
      }
      const stillTicked = payablePeople(row, ownStatuses).filter((m) => {
        const other = personId(m);
        return other !== null && other !== id && !out.includes(other);
      });
      if (stillTicked.length === 0) return prev;
      return { ...prev, [row.registration_id]: [...out, id] };
    });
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
      .filter(isAutoSelectable)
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

  const handleSelectSamePlayerUnpaid = () => {
    if (!initialRow) return;
    const playerMemberIds = new Set(
      initialRow.members.map((m) => m.member_id).filter(Boolean) as string[],
    );
    const basePlayerName = initialRow.player_name.trim().toLocaleLowerCase();
    const matchedIds = selectableRows
      .filter(isAutoSelectable)
      .filter((r) => {
        if (
          playerMemberIds.size > 0 &&
          r.members.some((m) => m.member_id && playerMemberIds.has(m.member_id))
        ) {
          return true;
        }
        return (
          basePlayerName.length > 0 &&
          r.player_name.trim().toLocaleLowerCase() === basePlayerName
        );
      })
      .map((r) => r.registration_id);
    if (matchedIds.length > 0) {
      setSelectedRegIds(matchedIds.slice(0, 20));
      if (matchedIds.length > 20) {
        setError(t("maxSelectionError"));
      } else {
        setError((prev) =>
          prev === t("maxSelectionError") || prev === t("noPayableEntriesError")
            ? null
            : prev,
        );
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
    if (selectedRows.length === 0) {
      setError(
        hasPaidActivities ? t("noPayableEntriesError") : t("submitError"),
      );
      return;
    }

    const activeSelectedIds = selectedRows.map((r) => r.registration_id);
    if (
      hasPaidActivities &&
      selectedRows.every((r) => (r.entry_fee_amount ?? 0) <= 0)
    ) {
      setError(t("noPayableEntriesError"));
      return;
    }

    const formData = new FormData();
    formData.append("image", imageFile);
    formData.append("registration_ids", JSON.stringify(activeSelectedIds));
    const onlyFor = receiptEntryPeople(selectedRows, ownStatuses, leftOut);
    if (onlyFor) formData.append("entry_people", JSON.stringify(onlyFor));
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
      const res = await orOffline(submitPaymentReceipt(festivalSlug, formData));
      if (!res.ok || !res.data) {
        const code = String(res.errorBody?.code ?? "");
        if (res.status === 429) {
          setError(t("rateLimitError"));
        } else if (code === "no_payable_entries_selected") {
          setError(t("noPayableEntriesError"));
        } else if (code === "invalid_members" || code === "invalid_registrations") {
          setError(t("entriesChangedError"));
        } else if (code === "invalid_submitter_phone") {
          setError(t("invalidPhoneError"));
        } else if (code === "image_required") {
          setError(t("imageRequiredError"));
        } else if (code === "file_too_large") {
          setError(t("fileSizeError"));
        } else if (code === "invalid_image") {
          setError(t("fileTypeError"));
        } else {
          setError(replyError(res, t("submitError")));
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

            {feeInstructionsText ? (
              <div className="space-y-1 rounded-xl border border-border bg-secondary/40 p-3.5 text-base text-foreground">
                <p className="font-bold">{t("feeInstructionsHeading")}</p>
                <p className="whitespace-pre-wrap break-words leading-relaxed text-muted-foreground">
                  {feeInstructionsText}
                </p>
              </div>
            ) : null}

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

            {/* Multi-game / multi-member participant selection */}
            <div className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Label className="text-base">{t("familyMembersLabel")}</Label>
                <div className="flex flex-wrap items-center gap-1">
                  {initialRow ? (
                    <Button
                      type="button"
                      variant="ghost"
                      onClick={handleSelectSamePlayerUnpaid}
                      className="min-h-12 px-3 text-base text-primary"
                    >
                      {t("selectAllUnpaid")}
                    </Button>
                  ) : null}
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
              </div>
              <p className="text-base text-muted-foreground">
                {hasPaidActivities
                  ? t("familyMembersHint")
                  : t("allEntriesFreeHint")}
              </p>
              <div className="max-h-60 space-y-2 overflow-y-auto rounded-xl border border-border bg-card p-2">
                {selectableRows.map((row) => {
                  const disabled = isRowDisabled(row);
                  const isFree = (row.entry_fee_amount ?? 0) <= 0;
                  const staffStatus = row.staff_fields?.payment_status;
                  const ownMark = ownPaymentMark(row, ownStatuses);
                  const checked =
                    !disabled && selectedRegIds.includes(row.registration_id);
                  const playerLabel = pickField(locale, row, "player_name");
                  const activityLabel = pickField(locale, row, "activity_name");
                  const categoryLabel = pickField(locale, row, "category_name");
                  const villageLabel = pickField(locale, row, "village_unit");
                  const people = checked ? payablePeople(row, ownStatuses) : [];
                  const leftOutHere = leftOut[row.registration_id] ?? [];
                  const tickedCount = people.filter(
                    (m) => !leftOutHere.includes(personId(m) ?? ""),
                  ).length;
                  return (
                    <div key={row.registration_id} className="space-y-2">
                    <label
                      className={cn(
                        "flex min-h-12 items-start gap-3 rounded-lg border px-3 py-2.5 text-base transition-colors",
                        disabled
                          ? "cursor-not-allowed border-transparent bg-secondary/30 opacity-65"
                          : checked
                            ? "cursor-pointer border-primary bg-primary/10 text-foreground"
                            : "cursor-pointer border-transparent text-foreground hover:bg-secondary/50",
                      )}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        disabled={disabled}
                        onChange={() => toggleRegistration(row.registration_id)}
                        className="mt-1 h-5 w-5 shrink-0 accent-primary disabled:cursor-not-allowed"
                      />
                      <span className="min-w-0 flex-1 space-y-1 break-words">
                        <span className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold">{playerLabel}</span>
                          <span className="flex flex-wrap items-center gap-1.5">
                            {hasPaidActivities ? (
                              <Badge
                                variant={isFree ? "secondary" : "outline"}
                                className="text-base"
                              >
                                {isFree
                                  ? t("freeBadge")
                                  : t("entryFeeBadge", {
                                      amount: row.entry_fee_amount ?? 0,
                                    })}
                              </Badge>
                            ) : null}
                            {staffStatus === "VERIFIED" || ownMark === "PAID" ? (
                              <Badge variant="sports" className="text-base">
                                {t("alreadyVerifiedBadge")}
                              </Badge>
                            ) : ownMark === "OWN_SHARE_PAID" ? (
                              <Badge variant="sports" className="text-base">
                                {t("ownSharePaidBadge")}
                              </Badge>
                            ) : staffStatus === "PENDING" || ownMark === "PENDING" ? (
                              <Badge variant="preview" className="text-base">
                                {t("pendingBadge")}
                              </Badge>
                            ) : null}
                          </span>
                        </span>
                        <span className="block text-base text-muted-foreground">
                          {[activityLabel, categoryLabel, villageLabel]
                            .filter(Boolean)
                            .join(" · ")}
                        </span>
                        {hasPaidActivities && isFree ? (
                          <span className="block text-base text-muted-foreground">
                            {t("freeDisabledHint")}
                          </span>
                        ) : ownMark === "PAID" || ownMark === "OWN_SHARE_PAID" ? (
                          <span className="block text-base text-muted-foreground">
                            {ownMark === "PAID" ? t("alreadyPaidHint") : t("ownSharePaidHint")}
                          </span>
                        ) : null}
                      </span>
                    </label>
                    {people.length > 1 ? (
                      <fieldset className="ml-4 space-y-1 border-l-2 border-primary/40 pl-3">
                        <legend className="text-base font-semibold text-foreground">
                          {t("whoPaidLabel")}
                        </legend>
                        <p className="text-base text-muted-foreground">{t("whoPaidHint")}</p>
                        {people.map((person, idx) => {
                          const id = personId(person);
                          const ticked = id === null || !leftOutHere.includes(id);
                          return (
                            <label
                              key={id ?? `person-${idx}`}
                              className="flex min-h-12 cursor-pointer items-center gap-3 rounded-lg px-2 text-base text-foreground hover:bg-secondary/50"
                            >
                              <input
                                type="checkbox"
                                checked={ticked}
                                disabled={id === null || (ticked && tickedCount === 1)}
                                onChange={() => id && togglePerson(row, id)}
                                className="h-5 w-5 shrink-0 accent-primary disabled:cursor-not-allowed"
                              />
                              <span className="min-w-0 break-words">
                                {pickField(locale, person, "display_name")}
                              </span>
                            </label>
                          );
                        })}
                      </fieldset>
                    ) : null}
                    </div>
                  );
                })}
              </div>
            </div>

            {hasPaidActivities ? (
              <div
                aria-live="polite"
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-primary/30 bg-primary/5 p-4 text-base"
              >
                <div className="min-w-0 flex-1 space-y-1">
                  <p className="font-bold text-foreground">
                    {t("expectedTotalLabel")}
                  </p>
                  <p className="text-base text-muted-foreground">
                    {t("expectedTotalHint", {
                      count: expectedSummary.unitCount,
                    })}
                  </p>
                  <p className="text-base text-muted-foreground">
                    {usesPerTeamBasis
                      ? t("billingBasisPerTeamNote")
                      : usesPerEntryBasis
                        ? t("billingBasisPerEntryNote")
                        : t("billingBasisPerActivityNote")}
                  </p>
                </div>
                <div className="flex flex-col items-end gap-2">
                  <p className="font-mono text-2xl font-bold text-foreground">
                    {t("entryFeeBadge", {
                      amount: expectedSummary.expectedTotal,
                    })}
                  </p>
                  {expectedSummary.expectedTotal > 0 ? (
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() =>
                        setAmountText(String(expectedSummary.expectedTotal))
                      }
                      className="min-h-12 text-base"
                    >
                      {t("useExpectedAmount", {
                        amount: expectedSummary.expectedTotal,
                      })}
                    </Button>
                  ) : null}
                </div>
              </div>
            ) : null}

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
                  placeholder={
                    expectedSummary.expectedTotal > 0
                      ? t("amountExpectedPlaceholder", {
                          amount: expectedSummary.expectedTotal,
                        })
                      : t("amountPlaceholder")
                  }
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
                  selectedRows.length === 0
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
