"use client";

import { AlertTriangle, ShieldAlert, WifiOff } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useReplyError } from "@/components/domain/events/use-reply-error";
import { Button } from "@/components/ui/button";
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
import { groupCategoriesByActivity } from "@/lib/events/category-options";
import {
  changedValues,
  editTarget,
  initialApproxAge,
  type DirectEditValues,
} from "@/lib/events/direct-edit";
import { validateDobInput } from "@/lib/events/intake";
import {
  directEditParticipantRow,
  type ParticipantPaymentStatusEnum,
  type ParticipantSheetFilters,
  type ParticipantSheetRow,
  type PatchedAdminDirectEdit,
} from "@/lib/events/sheet-api";
import { orOffline } from "@/lib/connection";
import { pickField } from "@/lib/pick";

function distinctHi(enVal: string, hiVal: string | undefined): string {
  const cleanEn = enVal.trim();
  const cleanHi = (hiVal ?? "").trim();
  return cleanHi && cleanHi !== cleanEn ? cleanHi : "";
}

function normalizeGenderEnum(raw: string | undefined): string {
  const normalized = (raw ?? "").trim().toUpperCase().replace(/\s+/g, "_");
  switch (normalized) {
    case "MALE":
    case "FEMALE":
    case "OTHER":
    case "PREFER_NOT_TO_SAY":
      return normalized;
    default:
      return "";
  }
}

/** What the form shows for one person when it is opened. */
function memberFields(row: ParticipantSheetRow, idx: number) {
  const hasMulti = row.members.length > 1;
  const member = hasMulti ? row.members[idx] : undefined;
  const staff = hasMulti ? row.staff_members?.[idx] : row.staff_fields;
  const name = hasMulti ? (member?.display_name ?? "") : row.player_name;
  const nameHi = hasMulti ? member?.display_name_hi : row.player_name_hi;
  const village = member?.village_unit ?? row.village_unit;
  const villageHi = member?.village_unit_hi ?? row.village_unit_hi;
  const payment = staff?.payment_status ?? row.staff_fields?.payment_status ?? "UNVERIFIED";
  return {
    fullName: name,
    fullNameHi: distinctHi(name, nameHi),
    villageUnit: village,
    villageUnitHi: distinctHi(village, villageHi),
    phone: staff?.phone ?? "",
    dateOfBirth: staff?.date_of_birth ?? "",
    approxAge: initialApproxAge(staff),
    gender: normalizeGenderEnum(staff?.gender),
    fatherOrSpouseName: staff?.father_or_spouse_name ?? "",
    district: staff?.district ?? "",
    email: staff?.email ?? "",
    isFreeEntry: payment === "FREE",
    paymentStatus: (payment === "FREE"
      ? "UNVERIFIED"
      : payment) as ParticipantPaymentStatusEnum,
    paymentNote: staff?.payment_note ?? row.staff_fields?.payment_note ?? "",
  };
}

/** What the form shows for the entry itself when it is opened. */
function entryFields(row: ParticipantSheetRow) {
  const isTeam = row.members.length > 1;
  return {
    teamName: isTeam ? row.player_name : "",
    teamNameHi: isTeam ? distinctHi(row.player_name, row.player_name_hi) : "",
    categoryId: row.category_id,
    status: row.status,
    seedNumber: row.seed_number != null ? String(row.seed_number) : "",
    needsPartner: Boolean(row.needs_partner),
    requestedPartnerName:
      row.needs_partner && row.partner_team !== "Looking for a partner" ? row.partner_team : "",
    notes: row.staff_fields?.notes ?? "",
  };
}

type FormFields = ReturnType<typeof memberFields> & ReturnType<typeof entryFields>;

/** The form's fields as the server names them, leaving out what does not apply to this entry. */
function toEditValues(f: FormFields, row: ParticipantSheetRow): DirectEditValues {
  const isTeam = row.members.length > 1;
  return {
    full_name: f.fullName.trim(),
    full_name_hi: f.fullNameHi.trim(),
    village_unit: f.villageUnit.trim(),
    village_unit_hi: f.villageUnitHi.trim(),
    phone: f.phone.trim(),
    date_of_birth: f.dateOfBirth.trim() || null,
    approx_age: f.approxAge.trim() ? Number(f.approxAge.trim()) : null,
    gender: f.gender,
    father_or_spouse_name: f.fatherOrSpouseName.trim(),
    district: f.district.trim(),
    email: f.email.trim(),
    ...(f.isFreeEntry
      ? {}
      : { payment_status: f.paymentStatus, payment_note: f.paymentNote.trim() }),
    category_id: f.categoryId,
    status: f.status as DirectEditValues["status"],
    seed_number: f.seedNumber.trim() ? Number(f.seedNumber.trim()) : null,
    notes: f.notes,
    ...(isTeam ? { team_name: f.teamName.trim(), team_name_hi: f.teamNameHi.trim() } : {}),
    ...(row.entry_type === "DOUBLES" && !isTeam
      ? {
          needs_partner: f.needsPartner,
          requested_partner_name: f.requestedPartnerName.trim(),
        }
      : {}),
  };
}

export function AdminDirectEditSheet({
  open,
  onClose,
  festivalSlug,
  row,
  activities = [],
  categories,
  availablePartnerPeers,
  onSaved,
}: {
  open: boolean;
  onClose: () => void;
  festivalSlug: string;
  row: ParticipantSheetRow | null;
  activities?: ParticipantSheetFilters["activities"];
  categories: ParticipantSheetFilters["categories"];
  availablePartnerPeers: ParticipantSheetRow[];
  onSaved: () => void;
}) {
  const t = useTranslations("adminDirectEdit");
  const replyError = useReplyError();
  const tFees = useTranslations("eventManager.fees");
  const locale = useLocale();

  const [selectedMemberIdx, setSelectedMemberIdx] = React.useState(0);
  const [fullName, setFullName] = React.useState("");
  const [fullNameHi, setFullNameHi] = React.useState("");
  const [villageUnit, setVillageUnit] = React.useState("");
  const [villageUnitHi, setVillageUnitHi] = React.useState("");
  const [teamName, setTeamName] = React.useState("");
  const [teamNameHi, setTeamNameHi] = React.useState("");

  const [categoryId, setCategoryId] = React.useState("");
  const [status, setStatus] = React.useState<ParticipantSheetRow["status"]>("REGISTERED");
  const [seedNumber, setSeedNumber] = React.useState("");
  const [needsPartner, setNeedsPartner] = React.useState(false);
  const [requestedPartnerName, setRequestedPartnerName] = React.useState("");
  const [partnerRegId, setPartnerRegId] = React.useState("");
  const [notes, setNotes] = React.useState("");

  const [phone, setPhone] = React.useState("");
  const [dateOfBirth, setDateOfBirth] = React.useState("");
  const [approxAge, setApproxAge] = React.useState("");
  const [gender, setGender] = React.useState("");
  const [fatherOrSpouseName, setFatherOrSpouseName] = React.useState("");
  const [district, setDistrict] = React.useState("");
  const [email, setEmail] = React.useState("");

  const [isFreeEntry, setIsFreeEntry] = React.useState(false);
  const [paymentStatus, setPaymentStatus] =
    React.useState<ParticipantPaymentStatusEnum>("UNVERIFIED");
  const [paymentNote, setPaymentNote] = React.useState("");

  const [confirmLockedStructural, setConfirmLockedStructural] = React.useState(false);
  const [isOffline, setIsOffline] = React.useState(false);
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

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

  const populateMemberFields = React.useCallback(
    (targetRow: ParticipantSheetRow, idx: number) => {
      const shown = memberFields(targetRow, idx);
      setFullName(shown.fullName);
      setFullNameHi(shown.fullNameHi);
      setVillageUnit(shown.villageUnit);
      setVillageUnitHi(shown.villageUnitHi);
      setPhone(shown.phone);
      setDateOfBirth(shown.dateOfBirth);
      setApproxAge(shown.approxAge);
      setGender(shown.gender);
      setFatherOrSpouseName(shown.fatherOrSpouseName);
      setDistrict(shown.district);
      setEmail(shown.email);
      setIsFreeEntry(shown.isFreeEntry);
      setPaymentStatus(shown.paymentStatus);
      setPaymentNote(shown.paymentNote);
    },
    [],
  );

  React.useEffect(() => {
    if (!open || !row) return;
    setSelectedMemberIdx(0);
    populateMemberFields(row, 0);
    const entry = entryFields(row);
    setTeamName(entry.teamName);
    setTeamNameHi(entry.teamNameHi);
    setCategoryId(entry.categoryId);
    setStatus(entry.status);
    setSeedNumber(entry.seedNumber);
    setNeedsPartner(entry.needsPartner);
    setRequestedPartnerName(entry.requestedPartnerName);
    setNotes(entry.notes);
    setPartnerRegId("");
    setConfirmLockedStructural(false);
    setError(null);
    setSaving(false);
  }, [open, row, populateMemberFields]);

  const compatibleCategories = React.useMemo(() => {
    if (!row) return [];
    return categories.filter(
      (cat) => cat.id === row.category_id || cat.entry_type === row.entry_type,
    );
  }, [categories, row]);

  const isStructuralChange = Boolean(
    row &&
      (categoryId !== row.category_id ||
        status !== row.status ||
        Boolean(partnerRegId)),
  );
  const groupedCompatibleCategories = React.useMemo(
    () => groupCategoriesByActivity(locale, compatibleCategories, activities),
    [locale, compatibleCategories, activities],
  );

  const moduleOf = (id: string) => categories.find((cat) => cat.id === id)?.module_id;
  const isOtherActivity = Boolean(
    row && categoryId !== row.category_id && moduleOf(categoryId) !== moduleOf(row.category_id),
  );
  const needsLockedConfirm = Boolean(
    row?.is_locked_for_draw && isStructuralChange,
  );
  const isTeamRow = Boolean(row && row.members.length > 1);
  const canInstantPair = Boolean(
    row &&
      row.entry_type === "DOUBLES" &&
      row.members.length === 1 &&
      availablePartnerPeers.length > 0,
  );

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!row || saving) return;
    setError(null);

    if (typeof navigator !== "undefined" && !navigator.onLine) {
      setIsOffline(true);
      setError(t("offlineNotice"));
      return;
    }

    if (dateOfBirth.trim()) {
      const dobCheck = validateDobInput(dateOfBirth.trim());
      if (!dobCheck.valid || !dobCheck.iso) {
        setError(t("dobInvalidError"));
        return;
      }
    }

    if (!dateOfBirth.trim() && approxAge.trim()) {
      const parsedAge = Number(approxAge.trim());
      if (!Number.isInteger(parsedAge) || parsedAge < 1 || parsedAge > 120) {
        setError(t("ageInvalidError"));
        return;
      }
    }

    const cleanSeed = seedNumber.trim();
    if (cleanSeed) {
      const parsedSeed = Number(cleanSeed);
      if (!Number.isInteger(parsedSeed) || parsedSeed < 1) {
        setError(t("seedInvalidError"));
        return;
      }
    }

    if (needsLockedConfirm && !confirmLockedStructural) {
      setError(t("lockedStructuralBody"));
      return;
    }

    const selectedMember = isTeamRow
      ? row.members[selectedMemberIdx]
      : row.members[0];

    const memberIdx = isTeamRow ? selectedMemberIdx : 0;
    const opened = toEditValues({ ...memberFields(row, memberIdx), ...entryFields(row) }, row);
    const current = toEditValues(
      {
        fullName,
        fullNameHi,
        villageUnit,
        villageUnitHi,
        phone,
        dateOfBirth,
        approxAge,
        gender,
        fatherOrSpouseName,
        district,
        email,
        isFreeEntry,
        paymentStatus,
        paymentNote,
        teamName,
        teamNameHi,
        categoryId,
        status,
        seedNumber,
        needsPartner,
        requestedPartnerName,
        notes,
      },
      row,
    );
    const payload: PatchedAdminDirectEdit = {
      ...editTarget(selectedMember),
      ...changedValues(opened, current),
      confirm_locked_structural: confirmLockedStructural,
      override_cap: true,
    };
    if (partnerRegId && !isTeamRow) payload.partner_registration_id = partnerRegId;

    setSaving(true);
    try {
      const res = await orOffline(
        directEditParticipantRow(festivalSlug, row.registration_id, payload),
      );
      if (!res.ok) {
        const code = String(res.errorBody?.code ?? "");
        if (res.status === 403 || code === "forbidden") {
          setError(t("forbiddenError"));
        } else if (code === "payment_changed") {
          setError(t("paymentChangedError"));
        } else if (code === "restore_conflict_active_entry") {
          setError(t("restoreConflictError"));
        } else if (code === "invalid_phone") {
          setError(t("invalidPhoneError"));
        } else if (code === "invalid_date_of_birth") {
          setError(t("dobInvalidError"));
        } else if (code === "invalid_seed_number") {
          setError(t("seedInvalidError"));
        } else if (code === "locked_structural_confirmation_required") {
          setError(t("lockedStructuralBody"));
        } else {
          setError(replyError(res, t("saveError")));
        }
        return;
      }
      onSaved();
      onClose();
    } catch {
      if (typeof navigator !== "undefined" && !navigator.onLine) {
        setIsOffline(true);
        setError(t("offlineNotice"));
      } else {
        setError(t("saveError"));
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <Sheet
      open={open}
      onOpenChange={(nextOpen) => {
        if (!nextOpen) onClose();
      }}
    >
      <SheetContent className="w-full max-w-xl overflow-y-auto p-5 sm:max-w-xl sm:p-6">
        <SheetHeader className="pr-12">
          <SheetTitle className="text-xl font-bold">{t("title")}</SheetTitle>
          {row ? (
            <SheetDescription className="text-base leading-relaxed">
              {pickField(locale, row, "activity_name")} ·{" "}
              {pickField(locale, row, "category_name")} ·{" "}
              {pickField(locale, row, "player_name")}
            </SheetDescription>
          ) : null}
        </SheetHeader>

        {row ? (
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

            <div className="flex items-start gap-2.5 rounded-xl border border-primary/30 bg-primary/5 p-3.5 text-base text-foreground">
              <ShieldAlert
                className="mt-0.5 h-5 w-5 shrink-0 text-primary"
                aria-hidden="true"
              />
              <span>{t("instantSaveNotice")}</span>
            </div>

            {isTeamRow ? (
              <>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-2">
                    <Label htmlFor="admin-edit-team-en" className="text-base">
                      {t("teamNameEnLabel")}
                    </Label>
                    <Input
                      id="admin-edit-team-en"
                      value={teamName}
                      onChange={(e) => setTeamName(e.target.value)}
                      maxLength={120}
                      className="min-h-12 text-base"
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="admin-edit-team-hi" className="text-base">
                      {t("teamNameHiLabel")}
                    </Label>
                    <Input
                      id="admin-edit-team-hi"
                      value={teamNameHi}
                      onChange={(e) => setTeamNameHi(e.target.value)}
                      maxLength={120}
                      className="min-h-12 text-base"
                    />
                  </div>
                </div>

                <div className="space-y-2">
                  <Label htmlFor="admin-edit-member" className="text-base">
                    {t("memberSelectLabel")}
                  </Label>
                  <select
                    id="admin-edit-member"
                    value={String(selectedMemberIdx)}
                    onChange={(e) => {
                      const nextIdx = Number(e.target.value);
                      setSelectedMemberIdx(nextIdx);
                      populateMemberFields(row, nextIdx);
                    }}
                    className="flex min-h-12 w-full rounded-lg border border-input bg-background px-3 py-2 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    {row.members.map((member, idx) => (
                      <option
                        key={member.member_id ?? `guest-${idx}`}
                        value={String(idx)}
                      >
                        {pickField(locale, member, "display_name")}
                      </option>
                    ))}
                  </select>
                </div>
              </>
            ) : null}

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="admin-edit-name-en" className="text-base">
                  {t("fullNameEnLabel")}
                </Label>
                <Input
                  id="admin-edit-name-en"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  maxLength={150}
                  className="min-h-12 text-base"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="admin-edit-name-hi" className="text-base">
                  {t("fullNameHiLabel")}
                </Label>
                <Input
                  id="admin-edit-name-hi"
                  value={fullNameHi}
                  onChange={(e) => setFullNameHi(e.target.value)}
                  maxLength={150}
                  className="min-h-12 text-base"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="admin-edit-village-en" className="text-base">
                  {t("villageEnLabel")}
                </Label>
                <Input
                  id="admin-edit-village-en"
                  value={villageUnit}
                  onChange={(e) => setVillageUnit(e.target.value)}
                  maxLength={120}
                  className="min-h-12 text-base"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="admin-edit-village-hi" className="text-base">
                  {t("villageHiLabel")}
                </Label>
                <Input
                  id="admin-edit-village-hi"
                  value={villageUnitHi}
                  onChange={(e) => setVillageUnitHi(e.target.value)}
                  maxLength={120}
                  className="min-h-12 text-base"
                />
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-3">
              <div className="space-y-2 sm:col-span-2">
                <Label htmlFor="admin-edit-category" className="text-base">
                  {t("categoryLabel")}
                </Label>
                <select
                  id="admin-edit-category"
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
                {isOtherActivity ? (
                  <p role="status" className="text-base text-foreground">
                    {t("otherActivityHint")}
                  </p>
                ) : null}
              </div>
              <div className="space-y-2">
                <Label htmlFor="admin-edit-seed" className="text-base">
                  {t("seedLabel")}
                </Label>
                <Input
                  id="admin-edit-seed"
                  type="number"
                  min={1}
                  value={seedNumber}
                  onChange={(e) => setSeedNumber(e.target.value)}
                  className="min-h-12 text-base"
                />
              </div>
            </div>

            <div className="space-y-2">
              <Label htmlFor="admin-edit-status" className="text-base">
                {t("statusLabel")}
              </Label>
              <select
                id="admin-edit-status"
                value={status}
                onChange={(e) =>
                  setStatus(e.target.value as ParticipantSheetRow["status"])
                }
                className="flex min-h-12 w-full rounded-lg border border-input bg-background px-3 py-2 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <option value="REGISTERED">{t("statusRegistered")}</option>
                <option value="CHECKED_IN">{t("statusCheckedIn")}</option>
                <option value="WITHDRAWN">{t("statusWithdrawn")}</option>
                <option value="DISQUALIFIED">{t("statusDisqualified")}</option>
              </select>
            </div>

            {row.entry_type === "DOUBLES" && !isTeamRow ? (
              <div className="space-y-3 rounded-xl border border-border bg-secondary/20 p-4">
                <label className="flex min-h-12 cursor-pointer items-center gap-3 text-base text-foreground">
                  <input
                    type="checkbox"
                    checked={needsPartner}
                    onChange={(e) => setNeedsPartner(e.target.checked)}
                    className="h-5 w-5 rounded border-input accent-primary"
                  />
                  <span className="font-semibold">{t("needsPartnerLabel")}</span>
                </label>

                <div className="space-y-2">
                  <Label htmlFor="admin-edit-req-partner" className="text-base">
                    {t("requestedPartnerLabel")}
                  </Label>
                  <Input
                    id="admin-edit-req-partner"
                    value={requestedPartnerName}
                    onChange={(e) => setRequestedPartnerName(e.target.value)}
                    maxLength={150}
                    className="min-h-12 bg-card text-base"
                  />
                </div>

                {canInstantPair ? (
                  <div className="space-y-2">
                    <Label htmlFor="admin-edit-pair-pick" className="text-base">
                      {t("partnerPickLabel")}
                    </Label>
                    <select
                      id="admin-edit-pair-pick"
                      value={partnerRegId}
                      onChange={(e) => setPartnerRegId(e.target.value)}
                      className="flex min-h-12 w-full rounded-lg border border-input bg-card px-3 py-2 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    >
                      <option value="">{t("partnerPickNone")}</option>
                      {availablePartnerPeers.map((peer) => (
                        <option
                          key={peer.registration_id}
                          value={peer.registration_id}
                        >
                          {pickField(locale, peer, "player_name")}
                          {pickField(locale, peer, "village_unit")
                            ? ` (${pickField(locale, peer, "village_unit")})`
                            : ""}
                        </option>
                      ))}
                    </select>
                  </div>
                ) : null}
              </div>
            ) : null}

            <div className="space-y-2">
              <Label htmlFor="admin-edit-notes" className="text-base">
                {t("notesLabel")}
              </Label>
              <Textarea
                id="admin-edit-notes"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                className="min-h-20 text-base"
              />
            </div>

            <div className="space-y-4 rounded-xl border border-border bg-secondary/20 p-4">
              <p className="text-base font-bold text-foreground">
                {t("privateHeading")}
              </p>
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="admin-edit-phone" className="text-base">
                    {t("phoneLabel")}
                  </Label>
                  <Input
                    id="admin-edit-phone"
                    type="tel"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    className="min-h-12 bg-card text-base"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="admin-edit-dob" className="text-base">
                    {t("dobLabel")}
                  </Label>
                  <Input
                    id="admin-edit-dob"
                    type="date"
                    value={dateOfBirth}
                    onChange={(e) => setDateOfBirth(e.target.value)}
                    className="min-h-12 bg-card text-base"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="admin-edit-age" className="text-base">
                    {t("approxAgeLabel")}
                  </Label>
                  <Input
                    id="admin-edit-age"
                    type="number"
                    min={1}
                    max={120}
                    value={dateOfBirth.trim() ? "" : approxAge}
                    disabled={Boolean(dateOfBirth.trim())}
                    onChange={(e) => setApproxAge(e.target.value)}
                    className="min-h-12 bg-card text-base"
                  />
                  {dateOfBirth.trim() ? (
                    <p className="text-base text-muted-foreground">
                      {t("approxAgeFromDobHint")}
                    </p>
                  ) : null}
                </div>
                <div className="space-y-2">
                  <Label htmlFor="admin-edit-gender" className="text-base">
                    {t("genderLabel")}
                  </Label>
                  <select
                    id="admin-edit-gender"
                    value={gender}
                    onChange={(e) => setGender(e.target.value)}
                    className="flex min-h-12 w-full rounded-lg border border-input bg-card px-3 py-2 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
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
                  <Label htmlFor="admin-edit-father" className="text-base">
                    {t("fatherLabel")}
                  </Label>
                  <Input
                    id="admin-edit-father"
                    value={fatherOrSpouseName}
                    onChange={(e) => setFatherOrSpouseName(e.target.value)}
                    className="min-h-12 bg-card text-base"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="admin-edit-district" className="text-base">
                    {t("districtLabel")}
                  </Label>
                  <Input
                    id="admin-edit-district"
                    value={district}
                    onChange={(e) => setDistrict(e.target.value)}
                    className="min-h-12 bg-card text-base"
                  />
                </div>
                <div className="space-y-2 sm:col-span-2">
                  <Label htmlFor="admin-edit-email" className="text-base">
                    {t("emailLabel")}
                  </Label>
                  <Input
                    id="admin-edit-email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="min-h-12 bg-card text-base"
                  />
                </div>
              </div>
            </div>

            <div className="space-y-4 rounded-xl border border-border bg-secondary/20 p-4">
              <p className="text-base font-bold text-foreground">
                {t("paymentHeading")}
              </p>
              {isFreeEntry ? (
                <div className="rounded-lg border border-border bg-card px-3 py-2.5 text-base font-semibold text-foreground">
                  {tFees("freeLabel")}
                </div>
              ) : (
                <>
                  <div className="space-y-2">
                    <Label htmlFor="admin-edit-payment-status" className="text-base">
                      {t("paymentStatusLabel")}
                    </Label>
                    <select
                      id="admin-edit-payment-status"
                      value={paymentStatus}
                      onChange={(e) =>
                        setPaymentStatus(
                          e.target.value as ParticipantPaymentStatusEnum,
                        )
                      }
                      className="flex min-h-12 w-full rounded-lg border border-input bg-card px-3 py-2 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    >
                      <option value="UNVERIFIED">{t("paymentUnverified")}</option>
                      <option value="PENDING">{t("paymentPending")}</option>
                      <option value="VERIFIED">{t("paymentVerified")}</option>
                      <option value="REJECTED">{t("paymentRejected")}</option>
                    </select>
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="admin-edit-payment-note" className="text-base">
                      {t("paymentNoteLabel")}
                    </Label>
                    <Input
                      id="admin-edit-payment-note"
                      value={paymentNote}
                      onChange={(e) => setPaymentNote(e.target.value)}
                      maxLength={300}
                      className="min-h-12 bg-card text-base"
                    />
                  </div>
                </>
              )}
            </div>

            {needsLockedConfirm ? (
              <div className="space-y-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-base text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100">
                <div className="flex items-start gap-2.5">
                  <AlertTriangle
                    className="mt-0.5 h-5 w-5 shrink-0"
                    aria-hidden="true"
                  />
                  <div className="space-y-1">
                    <p className="font-bold">{t("lockedStructuralTitle")}</p>
                    <p>{t("lockedStructuralBody")}</p>
                  </div>
                </div>
                <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-lg border border-amber-400 bg-card px-3 py-2 text-foreground dark:border-amber-700">
                  <input
                    type="checkbox"
                    checked={confirmLockedStructural}
                    onChange={(e) =>
                      setConfirmLockedStructural(e.target.checked)
                    }
                    className="h-5 w-5 shrink-0 accent-primary"
                  />
                  <span className="font-semibold">
                    {t("lockedStructuralConfirm")}
                  </span>
                </label>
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
                disabled={saving || isOffline}
                className="min-h-12 flex-1 text-base"
              >
                {saving ? t("saving") : t("saveButton")}
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={onClose}
                disabled={saving}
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
