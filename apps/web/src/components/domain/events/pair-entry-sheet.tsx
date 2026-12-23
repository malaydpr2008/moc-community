"use client";

import { Plus, Search, Users } from "lucide-react";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useState } from "react";

import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { createCategoryPair } from "@/lib/events/api";
import type { EntryPerson } from "@/lib/entries";
import { cn } from "@/lib/utils";
import { plainError } from "@/lib/connection";

type RegistrationWarning = { code: string; genders?: string[] };

function hasMixedDoublesSameGenderWarning(data: unknown): boolean {
  if (!data || typeof data !== "object") return false;
  const warnings = (data as { warnings?: unknown }).warnings;
  if (!Array.isArray(warnings)) return false;
  return warnings.some(
    (w): w is RegistrationWarning =>
      typeof w === "object" &&
      w !== null &&
      (w as { code?: unknown }).code === "mixed_doubles_same_gender",
  );
}

/**
 * Spec 022 US2: add a Doubles pair in two fast ways on one sheet:
 * 1) Pick two players from the member register (or type a guest partner), OR
 * 2) Type a quick pair name (e.g., "Ramesh & Suresh").
 */
export function PairEntrySheet({
  open,
  onOpenChange,
  categoryId,
  listName,
  people,
  enteredMemberIds,
  onDone,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  categoryId: string;
  listName: string;
  people: EntryPerson[];
  enteredMemberIds: Set<string>;
  onDone: () => void | Promise<void>;
}) {
  const t = useTranslations("pairEntry");
  const tListBuilder = useTranslations("listBuilder");
  const [mode, setMode] = useState<"pick" | "quick" | "looking">("pick");
  const [searchA, setSearchA] = useState("");
  const [searchB, setSearchB] = useState("");
  const [memberAId, setMemberAId] = useState<string>("");
  const [guestA, setGuestA] = useState("");
  const [memberBId, setMemberBId] = useState<string>("");
  const [guestB, setGuestB] = useState("");
  const [pairName, setPairName] = useState("");
  const [requestedPartnerName, setRequestedPartnerName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [warning, setWarning] = useState<string | null>(null);
  const [sameGenderWarning, setSameGenderWarning] = useState(false);

  const available = useMemo(
    () => people.filter((p) => !enteredMemberIds.has(p.id)),
    [people, enteredMemberIds],
  );

  const listA = useMemo(() => {
    const clean = searchA.trim().toLowerCase();
    return available
      .filter((p) => p.id !== memberBId)
      .filter(
        (p) =>
          !clean ||
          p.full_name.toLowerCase().includes(clean) ||
          (p.village_unit ?? "").toLowerCase().includes(clean),
      )
      .slice(0, 8);
  }, [available, searchA, memberBId]);

  const listB = useMemo(() => {
    const clean = searchB.trim().toLowerCase();
    return available
      .filter((p) => p.id !== memberAId)
      .filter(
        (p) =>
          !clean ||
          p.full_name.toLowerCase().includes(clean) ||
          (p.village_unit ?? "").toLowerCase().includes(clean),
      )
      .slice(0, 8);
  }, [available, searchB, memberAId]);

  const selectedA = available.find((p) => p.id === memberAId) ?? null;
  const selectedB = available.find((p) => p.id === memberBId) ?? null;

  const clearMessages = useCallback(() => {
    setError(null);
    setWarning(null);
    setSameGenderWarning(false);
  }, []);

  const reset = useCallback(() => {
    setSearchA("");
    setSearchB("");
    setMemberAId("");
    setGuestA("");
    setMemberBId("");
    setGuestB("");
    setPairName("");
    setRequestedPartnerName("");
    setError(null);
  }, []);

  useEffect(() => {
    clearMessages();
    reset();
  }, [categoryId, clearMessages, reset]);

  const handleOpenChange = (next: boolean) => {
    if (!next) {
      clearMessages();
      reset();
    }
    onOpenChange(next);
  };

  const canSubmit =
    mode === "quick"
      ? pairName.trim().length > 0
      : mode === "looking"
        ? Boolean(memberAId)
        : Boolean((memberAId || guestA.trim()) && (memberBId || guestB.trim()));

  const handleSave = async () => {
    if (!canSubmit) return;
    setBusy(true);
    setError(null);
    setWarning(null);
    setSameGenderWarning(false);
    const payload =
      mode === "quick"
        ? { pair_name: pairName.trim() }
        : mode === "looking"
          ? {
              member_a_id: memberAId,
              needs_partner: true,
              requested_partner_name: requestedPartnerName.trim(),
            }
          : {
              member_a_id: memberAId || null,
              guest_a_name: memberAId ? "" : guestA.trim(),
              member_b_id: memberBId || null,
              guest_b_name: memberBId ? "" : guestB.trim(),
              pair_name: pairName.trim(),
            };
    const res = await createCategoryPair(categoryId, payload);
    setBusy(false);
    if (!res.ok || !res.data) {
      setError(res.status === 409 ? t("alreadyEntered") : plainError(res) || t("saveError"));
      return;
    }
    if (res.data.misfits.length > 0) {
      setWarning(t("misfitNote", { count: res.data.misfits.length }));
    }
    setSameGenderWarning(hasMixedDoublesSameGenderWarning(res.data));
    reset();
    await onDone();
  };

  return (
    <Sheet open={open} onOpenChange={handleOpenChange}>
      <SheetContent className="overflow-y-auto">
        <SheetHeader>
          <SheetTitle className="flex items-center gap-2">
            <Users className="h-5 w-5 text-primary" />
            {t("title")}
          </SheetTitle>
          <SheetDescription>{t("subtitle", { list: listName })}</SheetDescription>
        </SheetHeader>

        <div className="mt-4 space-y-4">
          <div role="tablist" className="grid grid-cols-3 gap-1 rounded-xl bg-muted p-1">
            <button
              type="button"
              role="tab"
              aria-selected={mode === "pick"}
              onClick={() => {
                setMode("pick");
                clearMessages();
              }}
              className={cn(
                "min-h-12 rounded-lg px-2 text-sm font-semibold",
                mode === "pick" ? "bg-background shadow-xs" : "text-muted-foreground",
              )}
            >
              {t("pickMode")}
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === "quick"}
              onClick={() => {
                setMode("quick");
                clearMessages();
              }}
              className={cn(
                "min-h-12 rounded-lg px-2 text-sm font-semibold",
                mode === "quick" ? "bg-background shadow-xs" : "text-muted-foreground",
              )}
            >
              {t("quickMode")}
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === "looking"}
              onClick={() => {
                setMode("looking");
                clearMessages();
              }}
              className={cn(
                "min-h-12 rounded-lg px-2 text-sm font-semibold",
                mode === "looking" ? "bg-background shadow-xs" : "text-muted-foreground",
              )}
            >
              {t("lookingMode")}
            </button>
          </div>

          {mode === "pick" ? (
            <div className="space-y-4">
              <PartnerPicker
                label={t("partnerOne")}
                searchPlaceholder={t("searchMember")}
                guestPlaceholder={t("orGuestName")}
                clearLabel={t("change")}
                search={searchA}
                onSearch={setSearchA}
                selected={selectedA}
                onSelect={(id) => {
                  setMemberAId(id);
                  setGuestA("");
                }}
                onClear={() => setMemberAId("")}
                guest={guestA}
                onGuest={(v) => {
                  setGuestA(v);
                  if (v) setMemberAId("");
                }}
                choices={listA}
              />

              <PartnerPicker
                label={t("partnerTwo")}
                searchPlaceholder={t("searchMember")}
                guestPlaceholder={t("orGuestName")}
                clearLabel={t("change")}
                search={searchB}
                onSearch={setSearchB}
                selected={selectedB}
                onSelect={(id) => {
                  setMemberBId(id);
                  setGuestB("");
                }}
                onClear={() => setMemberBId("")}
                guest={guestB}
                onGuest={(v) => {
                  setGuestB(v);
                  if (v) setMemberBId("");
                }}
                choices={listB}
              />

              <label className="block space-y-1">
                <span className="text-base font-semibold">{t("optionalPairName")}</span>
                <input
                  value={pairName}
                  onChange={(e) => setPairName(e.target.value)}
                  placeholder={t("optionalPairHint")}
                  className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                />
              </label>
            </div>
          ) : mode === "looking" ? (
            <div className="space-y-3">
              <p className="text-base text-muted-foreground">{t("lookingHint")}</p>
              <PartnerPicker
                label={t("partnerOne")}
                searchPlaceholder={t("searchMember")}
                guestPlaceholder={t("orGuestName")}
                clearLabel={t("change")}
                search={searchA}
                onSearch={setSearchA}
                selected={selectedA}
                onSelect={(id) => {
                  setMemberAId(id);
                  setGuestA("");
                }}
                onClear={() => setMemberAId("")}
                guest=""
                onGuest={() => {}}
                allowGuest={false}
                choices={listA}
              />
              <label className="block space-y-1">
                <span className="text-base font-semibold">{t("requestedPartnerLabel")}</span>
                <input
                  value={requestedPartnerName}
                  onChange={(e) => setRequestedPartnerName(e.target.value)}
                  placeholder={t("requestedPartnerHint")}
                  maxLength={150}
                  className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                />
              </label>
            </div>
          ) : (
            <label className="block space-y-1">
              <span className="text-base font-semibold">{t("quickPairLabel")}</span>
              <input
                value={pairName}
                onChange={(e) => setPairName(e.target.value)}
                placeholder={t("quickPairHint")}
                className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
              />
            </label>
          )}

          {error && (
            <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 text-base font-semibold text-destructive">
              {error}
            </p>
          )}
          {warning && (
            <p role="status" className="rounded-lg bg-amber-100 px-3 py-2 text-base text-amber-950 dark:bg-amber-950/60 dark:text-amber-100">
              {warning}
            </p>
          )}
          {sameGenderWarning && (
            <p
              role="status"
              className="rounded-lg border border-amber-300 bg-amber-100 px-3 py-2.5 text-base font-semibold text-amber-950 dark:border-amber-800 dark:bg-amber-950/60 dark:text-amber-100"
            >
              {tListBuilder("mixedDoublesSameGenderWarning")}
            </p>
          )}

          <div className="flex gap-2 pt-2">
            <button
              type="button"
              disabled={busy || !canSubmit}
              onClick={() => void handleSave()}
              className="inline-flex min-h-12 flex-1 items-center justify-center gap-2 rounded-lg bg-primary px-4 text-base font-semibold text-primary-foreground disabled:opacity-50"
            >
              <Plus className="h-5 w-5" />
              {t("addPair")}
            </button>
            <button
              type="button"
              onClick={() => handleOpenChange(false)}
              className="inline-flex min-h-12 items-center justify-center rounded-lg border border-border bg-card px-4 text-base font-semibold"
            >
              {t("done")}
            </button>
          </div>
        </div>
      </SheetContent>
    </Sheet>
  );
}

function PartnerPicker({
  label,
  searchPlaceholder,
  guestPlaceholder,
  clearLabel,
  search,
  onSearch,
  selected,
  onSelect,
  onClear,
  guest,
  onGuest,
  allowGuest = true,
  choices,
}: {
  label: string;
  searchPlaceholder: string;
  guestPlaceholder: string;
  clearLabel: string;
  search: string;
  onSearch: (v: string) => void;
  selected: EntryPerson | null;
  onSelect: (id: string) => void;
  onClear: () => void;
  guest: string;
  onGuest: (v: string) => void;
  allowGuest?: boolean;
  choices: EntryPerson[];
}) {
  return (
    <div className="space-y-2 rounded-xl border border-border bg-muted/20 p-3">
      <p className="text-base font-bold">{label}</p>
      {selected ? (
        <div className="flex items-center justify-between gap-2 rounded-lg border border-primary bg-primary/5 px-3 py-2">
          <span className="text-base font-semibold">
            {selected.full_name}
            {selected.village_unit ? (
              <span className="ml-1.5 text-base font-normal text-muted-foreground">
                ({selected.village_unit})
              </span>
            ) : null}
          </span>
          <button
            type="button"
            onClick={onClear}
            className="min-h-12 rounded-lg px-3 text-base font-semibold text-primary hover:bg-primary/10"
          >
            {clearLabel}
          </button>
        </div>
      ) : (
        <>
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-3.5 h-5 w-5 text-muted-foreground" />
            <input
              value={search}
              onChange={(e) => onSearch(e.target.value)}
              placeholder={searchPlaceholder}
              className="min-h-12 w-full rounded-lg border border-border bg-background pl-10 pr-3 text-base"
            />
          </div>
          {choices.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {choices.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => onSelect(p.id)}
                  className="min-h-12 rounded-full border border-border bg-card px-3 text-base font-semibold hover:border-primary"
                >
                  {p.full_name}
                  {p.village_unit ? ` · ${p.village_unit}` : ""}
                </button>
              ))}
            </div>
          )}
          {allowGuest && (
            <input
              value={guest}
              onChange={(e) => onGuest(e.target.value)}
              placeholder={guestPlaceholder}
              className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
            />
          )}
        </>
      )}
    </div>
  );
}
