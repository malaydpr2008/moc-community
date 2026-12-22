"use client";

import { CheckCircle2, ChevronDown, ChevronUp, Lock, LogIn, WifiOff } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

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
import { Textarea } from "@/components/ui/textarea";
import { usePathname } from "@/i18n/routing";
import { groupCategoriesByActivity } from "@/lib/events/category-options";
import { validateDobInput } from "@/lib/events/intake";
import {
  submitRegistrationEditSuggestion,
  type EditSuggestionProposedChanges,
  type EditSuggestionReceipt,
  type ParticipantSheetFilters,
  type ParticipantSheetRow,
} from "@/lib/events/sheet-api";
import { orOffline } from "@/lib/connection";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

type PartnerEditMode = "keep" | "pick" | "custom";

function distinctHindiValue(enVal: string, hiVal: string | undefined): string {
  const cleanEn = enVal.trim();
  const cleanHi = (hiVal ?? "").trim();
  return cleanHi && cleanHi !== cleanEn ? cleanHi : "";
}

export function SuggestEditSheet({
  open,
  onClose,
  festivalSlug,
  row,
  activities = [],
  categories,
  availablePartnerPeers = [],
  isSignedIn,
  onSubmitted,
}: {
  open: boolean;
  onClose: () => void;
  festivalSlug: string;
  row: ParticipantSheetRow | null;
  activities?: ParticipantSheetFilters["activities"];
  categories: ParticipantSheetFilters["categories"];
  availablePartnerPeers?: ParticipantSheetRow[];
  isSignedIn: boolean;
  onSubmitted?: (receipt: EditSuggestionReceipt) => void;
}) {
  const t = useTranslations("suggestEdit");
  const replyError = useReplyError();
  const locale = useLocale();
  const pathname = usePathname();

  const [selectedMemberIdx, setSelectedMemberIdx] = React.useState<number>(0);
  const [fullName, setFullName] = React.useState("");
  const [fullNameHi, setFullNameHi] = React.useState("");
  const [villageUnit, setVillageUnit] = React.useState("");
  const [villageUnitHi, setVillageUnitHi] = React.useState("");
  const [categoryId, setCategoryId] = React.useState("");
  const [partnerName, setPartnerName] = React.useState("");
  const [partnerMode, setPartnerMode] = React.useState<PartnerEditMode>("keep");
  const [selectedPartnerRegId, setSelectedPartnerRegId] = React.useState("");
  const [needsPartner, setNeedsPartner] = React.useState(false);
  const [withdraw, setWithdraw] = React.useState(false);

  const [showPrivate, setShowPrivate] = React.useState(false);
  const [phone, setPhone] = React.useState("");
  const [dateOfBirth, setDateOfBirth] = React.useState("");
  const [approxAge, setApproxAge] = React.useState("");
  const [gender, setGender] = React.useState("");
  const [fatherOrSpouseName, setFatherOrSpouseName] = React.useState("");
  const [district, setDistrict] = React.useState("");

  const [reasonNote, setReasonNote] = React.useState("");
  const [submitterName, setSubmitterName] = React.useState("");
  const [submitterPhone, setSubmitterPhone] = React.useState("");

  const [isOffline, setIsOffline] = React.useState(false);
  const [submitting, setSubmitting] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [receipt, setReceipt] = React.useState<EditSuggestionReceipt | null>(null);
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
    const firstMember = row.members[0];
    const hasMulti = row.members.length > 1;
    const baseName = hasMulti ? (firstMember?.display_name ?? "") : row.player_name;
    const baseNameHi = hasMulti ? firstMember?.display_name_hi : row.player_name_hi;
    const baseVillage = hasMulti ? (firstMember?.village_unit ?? row.village_unit) : row.village_unit;
    const baseVillageHi = hasMulti
      ? (firstMember?.village_unit_hi ?? row.village_unit_hi)
      : row.village_unit_hi;
    setSelectedMemberIdx(0);
    setFullName(baseName);
    setFullNameHi(distinctHindiValue(baseName, baseNameHi));
    setVillageUnit(baseVillage);
    setVillageUnitHi(distinctHindiValue(baseVillage, baseVillageHi));
    setCategoryId(row.category_id);
    setPartnerName(row.needs_partner ? "" : (row.partner_team ?? ""));
    setPartnerMode("keep");
    setSelectedPartnerRegId("");
    setNeedsPartner(Boolean(row.needs_partner));
    setWithdraw(false);

    // Blind private fields always start completely blank (never expose existing values).
    setShowPrivate(false);
    setPhone("");
    setDateOfBirth("");
    setApproxAge("");
    setGender("");
    setFatherOrSpouseName("");
    setDistrict("");

    setReasonNote("");
    setSubmitterName("");
    setSubmitterPhone("");
    setError(null);
    setReceipt(null);
    setCopied(false);
    setSubmitting(false);
  }, [open, row]);

  const handleMemberChange = (nextIdxRaw: string) => {
    if (!row) return;
    const nextIdx = Number(nextIdxRaw);
    if (!Number.isInteger(nextIdx) || nextIdx < 0 || nextIdx >= row.members.length) {
      return;
    }
    setSelectedMemberIdx(nextIdx);
    const chosen = row.members[nextIdx];
    if (chosen) {
      const nextName = chosen.display_name;
      const nextVillage = chosen.village_unit ?? row.village_unit;
      setFullName(nextName);
      setFullNameHi(distinctHindiValue(nextName, chosen.display_name_hi));
      setVillageUnit(nextVillage);
      setVillageUnitHi(
        distinctHindiValue(nextVillage, chosen.village_unit_hi ?? row.village_unit_hi),
      );
    }
  };

  const compatibleCategories = React.useMemo(() => {
    if (!row) return [];
    const matches = categories.filter(
      (cat) =>
        cat.id === row.category_id ||
        (cat.entry_type === row.entry_type && !cat.is_locked_for_draw),
    );
    return matches.length > 0
      ? matches
      : [
          {
            id: row.category_id,
            module_id: row.module_id,
            name: row.category_name,
            name_hi: row.category_name_hi,
            entry_type: row.entry_type,
            is_locked_for_draw: row.is_locked_for_draw,
          },
        ];
  }, [categories, row]);

  const groupedCompatibleCategories = React.useMemo(
    () => groupCategoriesByActivity(locale, compatibleCategories, activities),
    [locale, compatibleCategories, activities],
  );

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!row || submitting) return;
    setError(null);

    if (typeof navigator !== "undefined" && !navigator.onLine) {
      setIsOffline(true);
      setError(t("offlineNotice"));
      return;
    }

    if (row.is_locked_for_draw) {
      setError(t("lockedError"));
      return;
    }

    const selectedMember =
      row.members.length > 1
        ? row.members[selectedMemberIdx] ?? row.members[0]
        : row.members[0];
    const selectedMemberId = selectedMember?.member_id ?? null;

    const baselineName =
      row.members.length > 1
        ? (selectedMember?.display_name ?? "")
        : row.player_name;
    const baselineNameHi = distinctHindiValue(
      baselineName,
      row.members.length > 1 ? selectedMember?.display_name_hi : row.player_name_hi,
    );
    const baselineVillage =
      row.members.length > 1
        ? (selectedMember?.village_unit ?? row.village_unit)
        : row.village_unit;
    const baselineVillageHi = distinctHindiValue(
      baselineVillage,
      row.members.length > 1
        ? (selectedMember?.village_unit_hi ?? row.village_unit_hi)
        : row.village_unit_hi,
    );
    const baselinePartner = row.needs_partner ? "" : (row.partner_team ?? "").trim();

    const proposed: EditSuggestionProposedChanges = {};

    const cleanName = fullName.trim();
    if (cleanName && cleanName !== baselineName.trim()) {
      proposed.full_name = cleanName;
    }

    const cleanNameHi = fullNameHi.trim();
    if (cleanNameHi && cleanNameHi !== baselineNameHi) {
      proposed.full_name_hi = cleanNameHi;
    }

    const cleanVillage = villageUnit.trim();
    if (cleanVillage && cleanVillage !== baselineVillage.trim()) {
      proposed.village_unit = cleanVillage;
    }

    const cleanVillageHi = villageUnitHi.trim();
    if (cleanVillageHi && cleanVillageHi !== baselineVillageHi) {
      proposed.village_unit_hi = cleanVillageHi;
    }

    if (categoryId && categoryId !== row.category_id) {
      proposed.category_id = categoryId;
    }

    const isDoublesRow = row.entry_type === "DOUBLES";
    const isSoloDoublesRow = isDoublesRow && row.members.length === 1;
    const canPickPartner = isSoloDoublesRow && Boolean(row.needs_partner);
    const cleanPartner = partnerName.trim();
    if (canPickPartner && partnerMode === "pick") {
      if (!selectedPartnerRegId) {
        setError(t("partnerNotAvailableError"));
        return;
      }
      if (selectedPartnerRegId === row.registration_id) {
        setError(t("selfPartnerError"));
        return;
      }
      proposed.partner_registration_id = selectedPartnerRegId;
    } else if (isDoublesRow && partnerMode === "custom") {
      if (cleanPartner && cleanPartner !== baselinePartner) {
        proposed.partner_name = cleanPartner;
      }
    } else if (!isDoublesRow && cleanPartner && cleanPartner !== baselinePartner) {
      proposed.partner_name = cleanPartner;
    }

    if (
      isSoloDoublesRow &&
      partnerMode !== "pick" &&
      needsPartner !== Boolean(row.needs_partner)
    ) {
      proposed.needs_partner = needsPartner;
    }

    if (withdraw) {
      if (!isSignedIn) {
        setError(t("withdrawLoginError"));
        return;
      }
      proposed.withdraw = true;
    }

    const cleanPhone = phone.trim();
    if (cleanPhone) {
      proposed.phone = cleanPhone;
    }

    const cleanDob = dateOfBirth.trim();
    if (cleanDob) {
      const dobCheck = validateDobInput(cleanDob);
      if (!dobCheck.valid || !dobCheck.iso) {
        setError(dobCheck.error === "future_date" ? t("dobFutureError") : t("dobInvalidError"));
        return;
      }
      proposed.date_of_birth = dobCheck.iso;
    }

    const cleanAge = approxAge.trim();
    if (cleanAge) {
      const parsedAge = Number(cleanAge);
      if (!Number.isInteger(parsedAge) || parsedAge < 1 || parsedAge > 120) {
        setError(t("ageInvalidError"));
        return;
      }
      proposed.approx_age = parsedAge;
    }

    if (gender) {
      proposed.gender = gender;
    }

    const cleanFather = fatherOrSpouseName.trim();
    if (cleanFather) {
      proposed.father_or_spouse_name = cleanFather;
    }

    const cleanDistrict = district.trim();
    if (cleanDistrict) {
      proposed.district = cleanDistrict;
    }

    const hasMemberFieldChange = Boolean(
      proposed.full_name ||
        proposed.full_name_hi ||
        proposed.village_unit ||
        proposed.village_unit_hi ||
        proposed.phone ||
        proposed.date_of_birth ||
        proposed.approx_age != null ||
        proposed.gender ||
        proposed.father_or_spouse_name ||
        proposed.district,
    );
    if (hasMemberFieldChange && selectedMemberId === null) {
      setError(t("memberNotEditableError"));
      return;
    }

    const cleanReason = reasonNote.trim();
    if (Object.keys(proposed).length === 0 && !cleanReason) {
      setError(t("emptyError"));
      return;
    }

    setSubmitting(true);
    try {
      const res = await orOffline(
        submitRegistrationEditSuggestion(festivalSlug, {
          registration_id: row.registration_id,
          target_member_id: selectedMemberId,
          proposed_changes: proposed,
          reason_note: cleanReason,
          submitter_name: isSignedIn ? undefined : submitterName.trim(),
          submitter_phone: isSignedIn ? undefined : submitterPhone.trim(),
        }),
      );

      if (!res.ok || !res.data) {
        const code = String(res.errorBody?.code ?? "");
        if (res.status === 401 || code === "login_required_for_withdraw") {
          setError(t("withdrawLoginError"));
        } else if (res.status === 409 && code === "registration_not_active") {
          setError(t("registrationNotActiveError"));
        } else if (res.status === 409 && code === "already_reviewed") {
          setError(t("alreadyReviewedError"));
        } else if (res.status === 409 && code === "target_member_missing") {
          setError(t("targetMemberMissingError"));
        } else if (res.status === 409 && code === "partner_no_longer_available") {
          setError(t("partnerNoLongerAvailableError"));
        } else if (res.status === 409 || code === "category_locked_for_draw") {
          setError(t("lockedError"));
        } else if (res.status === 429) {
          setError(t("rateLimitError"));
        } else if (code === "empty_suggestion") {
          setError(t("emptyError"));
        } else if (code === "self_partner_not_allowed") {
          setError(t("selfPartnerError"));
        } else if (code === "partner_not_available") {
          setError(t("partnerNotAvailableError"));
        } else if (code === "invalid_phone") {
          setError(t("invalidPhoneError"));
        } else if (code === "invalid_submitter_phone") {
          setError(t("invalidSubmitterPhoneError"));
        } else if (code === "invalid_date_of_birth") {
          setError(t("dobInvalidError"));
        } else if (code === "target_member_required") {
          setError(t("targetMemberRequiredError"));
        } else if (code === "member_not_editable") {
          setError(t("memberNotEditableError"));
        } else if (code === "target_member_missing") {
          setError(t("targetMemberMissingError"));
        } else if (code === "entry_limit_exceeded") {
          setError(t("entryLimitExceededError"));
        } else if (code === "category_full") {
          setError(t("categoryFullError"));
        } else if (code === "override_cap_forbidden") {
          setError(t("overrideCapForbiddenError"));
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

  const rawPath = pathname || `/events/${festivalSlug}`;
  const localizedPath =
    locale === "hi" && rawPath !== "/hi" && !rawPath.startsWith("/hi/")
      ? `/hi${rawPath}`
      : rawPath;
  const loginPrefix = locale === "hi" ? "/hi" : "";
  const loginHref = `${loginPrefix}/auth/login?next=${encodeURIComponent(localizedPath)}`;

  const isDoublesRow = Boolean(row && row.entry_type === "DOUBLES");
  const isSoloDoublesRow = Boolean(isDoublesRow && row && row.members.length === 1);
  const canPickPartner = Boolean(isSoloDoublesRow && row?.needs_partner);
  const selectablePeers = React.useMemo(
    () =>
      row && canPickPartner
        ? availablePartnerPeers.filter(
            (peer) =>
              peer.registration_id !== row.registration_id &&
              peer.category_id === row.category_id &&
              peer.needs_partner &&
              !peer.is_locked_for_draw,
          )
        : [],
    [availablePartnerPeers, row, canPickPartner],
  );
  const partnerModeOptions: ReadonlyArray<{
    key: PartnerEditMode;
    label: string;
    disabled?: boolean;
  }> = canPickPartner
    ? [
        { key: "keep", label: t("partnerModeKeep") },
        {
          key: "pick",
          label: t("partnerModePick"),
          disabled: selectablePeers.length === 0,
        },
        { key: "custom", label: t("partnerModeCustom") },
      ]
    : [
        { key: "keep", label: t("partnerModeKeep") },
        { key: "custom", label: t("partnerModeCustom") },
      ];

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
                <h3 className="text-lg font-bold">{t("successTitle")}</h3>
                <p className="text-base leading-relaxed">{t("successBody")}</p>
              </div>
            </div>

            <div className="rounded-lg border border-emerald-300 bg-card p-4 text-center dark:border-emerald-700">
              <p className="text-sm font-semibold text-muted-foreground">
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
                onClick={handleCopyCode}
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
        ) : row ? (
          <form onSubmit={handleSubmit} className="mt-2 space-y-5 pb-6">
            {isOffline ? (
              <div
                role="alert"
                className="flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-base text-amber-950 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-100"
              >
                <WifiOff className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
                <span>{t("offlineNotice")}</span>
              </div>
            ) : null}

            {row.is_locked_for_draw ? (
              <div
                role="alert"
                className="flex items-start gap-3 rounded-xl border border-border bg-secondary p-4 text-base text-foreground"
              >
                <Lock className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
                <span>{t("lockedError")}</span>
              </div>
            ) : null}

            <div className="rounded-xl border border-border bg-secondary/40 p-4 text-base text-muted-foreground">
              {t("reviewNotice")}
            </div>

            {row.members.length > 1 ? (
              <div className="space-y-2">
                <Label htmlFor="suggest-edit-member" className="text-base">
                  {t("memberSelectLabel")}
                </Label>
                <select
                  id="suggest-edit-member"
                  value={String(selectedMemberIdx)}
                  onChange={(e) => handleMemberChange(e.target.value)}
                  className="flex min-h-12 w-full rounded-lg border border-input bg-background px-3 py-2 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {row.members.map((member, idx) => {
                    const memberName = pickField(locale, member, "display_name");
                    const memberVillage = pickField(locale, member, "village_unit");
                    return (
                      <option
                        key={member.member_id ?? `guest-${idx}`}
                        value={String(idx)}
                      >
                        {memberName}
                        {memberVillage ? ` (${memberVillage})` : ""}
                      </option>
                    );
                  })}
                </select>
              </div>
            ) : null}

            <p className="text-base leading-relaxed text-muted-foreground">
              {t("bilingualHint")}
            </p>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="suggest-edit-name" className="text-base">
                  {t("fullNameEnLabel")}
                </Label>
                <Input
                  id="suggest-edit-name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  maxLength={150}
                  className="min-h-12 text-base"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="suggest-edit-name-hi" className="text-base">
                  {t("fullNameHiLabel")}
                </Label>
                <Input
                  id="suggest-edit-name-hi"
                  value={fullNameHi}
                  onChange={(e) => setFullNameHi(e.target.value)}
                  maxLength={150}
                  className="min-h-12 text-base"
                />
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="suggest-edit-village" className="text-base">
                  {t("villageEnLabel")}
                </Label>
                <Input
                  id="suggest-edit-village"
                  value={villageUnit}
                  onChange={(e) => setVillageUnit(e.target.value)}
                  maxLength={120}
                  className="min-h-12 text-base"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="suggest-edit-village-hi" className="text-base">
                  {t("villageHiLabel")}
                </Label>
                <Input
                  id="suggest-edit-village-hi"
                  value={villageUnitHi}
                  onChange={(e) => setVillageUnitHi(e.target.value)}
                  maxLength={120}
                  className="min-h-12 text-base"
                />
              </div>
            </div>

            <div className="space-y-2">
              <Label htmlFor="suggest-edit-category" className="text-base">
                {t("categoryLabel")}
              </Label>
              <select
                id="suggest-edit-category"
                value={categoryId}
                onChange={(e) => setCategoryId(e.target.value)}
                className="flex min-h-12 w-full rounded-lg border border-input bg-background px-3 py-2 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                {groupedCompatibleCategories.length > 1
                  ? groupedCompatibleCategories.map((group) =>
                      group.activityLabel ? (
                        <optgroup key={group.activityId} label={group.activityLabel}>
                          {group.options.map((opt) => (
                            <option key={opt.id} value={opt.id}>
                              {opt.fullLabel}
                            </option>
                          ))}
                        </optgroup>
                      ) : (
                        group.options.map((opt) => (
                          <option key={opt.id} value={opt.id}>
                            {opt.fullLabel}
                          </option>
                        ))
                      ),
                    )
                  : groupedCompatibleCategories.flatMap((group) =>
                      group.options.map((opt) => (
                        <option key={opt.id} value={opt.id}>
                          {opt.fullLabel}
                        </option>
                      )),
                    )}
              </select>
            </div>

            {isDoublesRow ? (
              <div className="space-y-3 rounded-xl border border-border bg-secondary/20 p-4">
                <p className="text-base font-semibold text-foreground">
                  {t("partnerSectionTitle")}
                </p>

                <div
                  role="group"
                  aria-label={t("partnerSectionTitle")}
                  className={cn(
                    "grid grid-cols-1 gap-2",
                    canPickPartner ? "min-[420px]:grid-cols-3" : "min-[420px]:grid-cols-2",
                  )}
                >
                  {partnerModeOptions.map((option) => (
                    <button
                      key={option.key}
                      type="button"
                      disabled={option.disabled}
                      aria-pressed={partnerMode === option.key}
                      onClick={() => {
                        setPartnerMode(option.key);
                        if (option.key !== "pick") setSelectedPartnerRegId("");
                      }}
                      className={cn(
                        "min-h-12 rounded-lg border px-3 py-2 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50",
                        partnerMode === option.key
                          ? "border-primary bg-primary text-primary-foreground"
                          : "border-input bg-card text-foreground hover:bg-secondary",
                      )}
                    >
                      {option.label}
                    </button>
                  ))}
                </div>

                {canPickPartner && selectablePeers.length === 0 ? (
                  <p className="rounded-lg border border-dashed border-border bg-card p-3 text-base text-muted-foreground">
                    {t("partnerAvailableEmpty")}
                  </p>
                ) : null}

                {canPickPartner && partnerMode === "pick" && selectablePeers.length > 0 ? (
                  <div className="space-y-2">
                    <p className="text-base text-muted-foreground">
                      {t("partnerAvailableLabel")}
                    </p>
                    <div className="max-h-60 space-y-2 overflow-y-auto pr-1">
                      {selectablePeers.map((peer) => {
                        const selected =
                          selectedPartnerRegId === peer.registration_id;
                        const peerName = pickField(locale, peer, "player_name");
                        const peerVillage = pickField(
                          locale,
                          peer,
                          "village_unit",
                        );
                        return (
                          <label
                            key={peer.registration_id}
                            className={cn(
                              "flex min-h-12 cursor-pointer items-center gap-3 rounded-xl border px-3 py-2.5 text-base transition-colors",
                              selected
                                ? "border-primary bg-primary/10 text-foreground"
                                : "border-border bg-card text-foreground hover:bg-secondary/50",
                            )}
                          >
                            <input
                              type="radio"
                              name="suggest-edit-partner-peer"
                              checked={selected}
                              onChange={() =>
                                setSelectedPartnerRegId(peer.registration_id)
                              }
                              className="h-5 w-5 shrink-0 accent-primary"
                            />
                            <span className="min-w-0 flex-1 break-words">
                              <span className="font-semibold">{peerName}</span>
                              {peerVillage ? (
                                <span className="text-muted-foreground">
                                  {" "}
                                  · {peerVillage}
                                </span>
                              ) : null}
                            </span>
                          </label>
                        );
                      })}
                    </div>
                  </div>
                ) : null}

                {partnerMode === "custom" ? (
                  <div className="space-y-2">
                    <Label htmlFor="suggest-edit-partner" className="text-base">
                      {t("partnerLabel")}
                    </Label>
                    <Input
                      id="suggest-edit-partner"
                      value={partnerName}
                      onChange={(e) => setPartnerName(e.target.value)}
                      maxLength={150}
                      placeholder={t("partnerPlaceholder")}
                      className="min-h-12 bg-card text-base"
                    />
                    <p className="text-base text-muted-foreground">
                      {t("partnerCustomHint")}
                    </p>
                  </div>
                ) : null}

                {isSoloDoublesRow && partnerMode !== "pick" ? (
                  <label className="flex min-h-12 cursor-pointer items-start gap-3 rounded-xl border border-border bg-card px-4 py-3 text-base text-foreground">
                    <input
                      type="checkbox"
                      checked={needsPartner}
                      onChange={(e) => setNeedsPartner(e.target.checked)}
                      className="mt-1 h-5 w-5 shrink-0 rounded border-input accent-primary"
                    />
                    <span className="space-y-0.5">
                      <span className="block font-semibold">
                        {t("partnerLookingLabel")}
                      </span>
                      <span className="block text-base text-muted-foreground">
                        {t("partnerLookingHint")}
                      </span>
                    </span>
                  </label>
                ) : null}
              </div>
            ) : (
              <div className="space-y-2">
                <Label htmlFor="suggest-edit-partner" className="text-base">
                  {t("partnerLabel")}
                </Label>
                <Input
                  id="suggest-edit-partner"
                  value={partnerName}
                  onChange={(e) => setPartnerName(e.target.value)}
                  maxLength={150}
                  placeholder={t("partnerPlaceholder")}
                  className="min-h-12 text-base"
                />
              </div>
            )}

            {isSignedIn ? (
              <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-xl border border-border bg-card px-4 py-3 text-base text-foreground">
                <input
                  type="checkbox"
                  checked={withdraw}
                  onChange={(e) => setWithdraw(e.target.checked)}
                  className="h-5 w-5 rounded border-input accent-primary"
                />
                <span>{t("withdrawLabel")}</span>
              </label>
            ) : (
              <div className="space-y-3 rounded-xl border border-border bg-secondary/40 p-4">
                <div className="flex items-start gap-2.5 text-base text-foreground">
                  <Lock className="mt-1 h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
                  <div className="space-y-1">
                    <p className="font-semibold">{t("withdrawLabel")}</p>
                    <p className="text-muted-foreground">
                      {t("withdrawLoginRequired")}
                    </p>
                  </div>
                </div>
                <Button
                  asChild
                  variant="outline"
                  className="min-h-12 w-full bg-card text-base text-foreground"
                >
                  <a href={loginHref}>
                    <LogIn className="h-5 w-5" aria-hidden="true" />
                    {t("withdrawSignInButton")}
                  </a>
                </Button>
              </div>
            )}

            <div className="overflow-hidden rounded-xl border border-border">
              <button
                type="button"
                aria-expanded={showPrivate}
                onClick={() => setShowPrivate((prev) => !prev)}
                className="flex min-h-12 w-full items-center justify-between gap-2 bg-secondary/50 px-4 py-3 text-left text-base font-semibold text-foreground transition-colors hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <span>{t("privateToggle")}</span>
                {showPrivate ? (
                  <ChevronUp className="h-5 w-5 shrink-0" aria-hidden="true" />
                ) : (
                  <ChevronDown className="h-5 w-5 shrink-0" aria-hidden="true" />
                )}
              </button>

              {showPrivate ? (
                <div className="space-y-4 border-t border-border p-4">
                  <p className="text-base leading-relaxed text-muted-foreground">
                    {t("privateHint")}
                  </p>

                  <div className="space-y-2">
                    <Label htmlFor="suggest-edit-phone" className="text-base">
                      {t("phoneLabel")}
                    </Label>
                    <Input
                      id="suggest-edit-phone"
                      type="tel"
                      inputMode="tel"
                      autoComplete="off"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      maxLength={20}
                      placeholder={t("blankPlaceholder")}
                      className="min-h-12 text-base"
                    />
                  </div>

                  <div className="grid gap-4 sm:grid-cols-2">
                    <div className="space-y-2">
                      <Label htmlFor="suggest-edit-dob" className="text-base">
                        {t("dobLabel")}
                      </Label>
                      <Input
                        id="suggest-edit-dob"
                        type="date"
                        value={dateOfBirth}
                        onChange={(e) => setDateOfBirth(e.target.value)}
                        className="min-h-12 text-base"
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="suggest-edit-age" className="text-base">
                        {t("approxAgeLabel")}
                      </Label>
                      <Input
                        id="suggest-edit-age"
                        type="number"
                        inputMode="numeric"
                        min={1}
                        max={120}
                        value={approxAge}
                        onChange={(e) => setApproxAge(e.target.value)}
                        placeholder={t("blankPlaceholder")}
                        className="min-h-12 text-base"
                      />
                    </div>
                  </div>

                  <div className="space-y-2">
                    <Label htmlFor="suggest-edit-gender" className="text-base">
                      {t("genderLabel")}
                    </Label>
                    <select
                      id="suggest-edit-gender"
                      value={gender}
                      onChange={(e) => setGender(e.target.value)}
                      className="flex min-h-12 w-full rounded-lg border border-input bg-background px-3 py-2 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    >
                      <option value="">{t("genderUnchanged")}</option>
                      <option value="MALE">{t("genderMale")}</option>
                      <option value="FEMALE">{t("genderFemale")}</option>
                      <option value="OTHER">{t("genderOther")}</option>
                      <option value="PREFER_NOT_TO_SAY">
                        {t("genderPreferNot")}
                      </option>
                    </select>
                  </div>

                  <div className="space-y-2">
                    <Label htmlFor="suggest-edit-father" className="text-base">
                      {t("fatherLabel")}
                    </Label>
                    <Input
                      id="suggest-edit-father"
                      value={fatherOrSpouseName}
                      onChange={(e) => setFatherOrSpouseName(e.target.value)}
                      maxLength={150}
                      placeholder={t("blankPlaceholder")}
                      className="min-h-12 text-base"
                    />
                  </div>

                  <div className="space-y-2">
                    <Label htmlFor="suggest-edit-district" className="text-base">
                      {t("districtLabel")}
                    </Label>
                    <Input
                      id="suggest-edit-district"
                      value={district}
                      onChange={(e) => setDistrict(e.target.value)}
                      maxLength={120}
                      placeholder={t("blankPlaceholder")}
                      className="min-h-12 text-base"
                    />
                  </div>
                </div>
              ) : null}
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <Label htmlFor="suggest-edit-reason" className="text-base">
                  {t("reasonLabel")}
                </Label>
                <span className="text-sm text-muted-foreground">
                  {reasonNote.length}/500
                </span>
              </div>
              <Textarea
                id="suggest-edit-reason"
                value={reasonNote}
                onChange={(e) => setReasonNote(e.target.value)}
                maxLength={500}
                placeholder={t("reasonPlaceholder")}
                className="min-h-24 text-base"
              />
            </div>

            {!isSignedIn ? (
              <div className="space-y-4 rounded-xl border border-border bg-secondary/30 p-4">
                <p className="text-base text-muted-foreground">
                  {t("guestInfoHint")}
                </p>
                <div className="space-y-2">
                  <Label htmlFor="suggest-edit-submitter-name" className="text-base">
                    {t("submitterNameLabel")}
                  </Label>
                  <Input
                    id="suggest-edit-submitter-name"
                    value={submitterName}
                    onChange={(e) => setSubmitterName(e.target.value)}
                    maxLength={150}
                    className="min-h-12 text-base"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="suggest-edit-submitter-phone" className="text-base">
                    {t("submitterPhoneLabel")}
                  </Label>
                  <Input
                    id="suggest-edit-submitter-phone"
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
                disabled={submitting || isOffline || row.is_locked_for_draw}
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
