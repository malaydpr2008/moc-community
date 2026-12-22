"use client";

import { ChevronDown } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { updateFestivalSettings } from "@/lib/events/ops-api";
import { toLocalInput } from "@/lib/entries";
import { lastDay } from "@/lib/events/games-setup";

type Fest = {
  slug?: string;
  who_can_join?: "MEMBERS" | "STAFF";
  public_intake_open?: boolean;
  entries_open_at?: string | null;
  entries_close_at?: string | null;
  max_sports_per_person?: number | null;
  max_cultural_per_person?: number | null;
  max_total_per_person?: number | null;
};

function capToInput(val: number | null | undefined): string {
  return val == null ? "" : String(val);
}

function parseCapInput(raw: string): { valid: boolean; value: number | null } {
  const text = raw.trim();
  if (!text) return { valid: true, value: null };
  if (!/^\d+$/.test(text)) return { valid: false, value: null };
  const n = Number(text);
  if (!Number.isInteger(n) || n < 1 || n > 50) return { valid: false, value: null };
  return { valid: true, value: n };
}

/** Spec 011 Part B / Spec 023 / Spec 024: entry controls, participation caps, public intake toggle, and dates. */
export function EntrySettings({
  festival,
  onChanged,
}: {
  festival: Fest;
  onChanged: (message: string | null, error?: string | null) => void | Promise<void>;
}) {
  const t = useTranslations("join");
  const tIntake = useTranslations("intake");
  const locale = useLocale();
  const localePrefix = locale === "hi" ? "/hi" : "";
  const [who, setWho] = useState<"MEMBERS" | "STAFF">(festival.who_can_join ?? "MEMBERS");
  const [copiedLink, setCopiedLink] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);
  const [opens, setOpens] = useState(toLocalInput(festival.entries_open_at));
  const [closes, setCloses] = useState(lastDay(festival.entries_close_at));
  const [maxSports, setMaxSports] = useState<string>(capToInput(festival.max_sports_per_person));
  const [maxCultural, setMaxCultural] = useState<string>(
    capToInput(festival.max_cultural_per_person),
  );
  const [maxTotal, setMaxTotal] = useState<string>(capToInput(festival.max_total_per_person));
  const [busy, setBusy] = useState(false);
  const slug = festival.slug ?? "";

  useEffect(() => {
    setWho(festival.who_can_join ?? "MEMBERS");
    setOpens(toLocalInput(festival.entries_open_at));
    setCloses(lastDay(festival.entries_close_at));
    setMaxSports(capToInput(festival.max_sports_per_person));
    setMaxCultural(capToInput(festival.max_cultural_per_person));
    setMaxTotal(capToInput(festival.max_total_per_person));
  }, [
    festival.slug,
    festival.who_can_join,
    festival.entries_open_at,
    festival.entries_close_at,
    festival.max_sports_per_person,
    festival.max_cultural_per_person,
    festival.max_total_per_person,
  ]);

  const save = async () => {
    if (!slug) return;
    if (opens && closes && closes < opens.slice(0, 10)) {
      await onChanged(null, t("error.close_before_open"));
      return;
    }
    const parsedSports = parseCapInput(maxSports);
    const parsedCultural = parseCapInput(maxCultural);
    const parsedTotal = parseCapInput(maxTotal);
    if (!parsedSports.valid || !parsedCultural.valid || !parsedTotal.valid) {
      await onChanged(null, t("capsInvalid"));
      return;
    }
    setBusy(true);
    const res = await updateFestivalSettings(slug, {
      who_can_join: who,
      entries_open_at: opens ? new Date(opens).toISOString() : null,
      entries_close_at: closes || null,
      max_sports_per_person: parsedSports.value,
      max_cultural_per_person: parsedCultural.value,
      max_total_per_person: parsedTotal.value,
    });
    setBusy(false);
    if (res.ok) await onChanged(t("settingsSaved"));
    else await onChanged(null, t("error.failed"));
  };

  const copyRegisterLink = async () => {
    if (!slug) return;
    const path = `${localePrefix}/events/${slug}/digitize`;
    const url = typeof window !== "undefined" ? `${window.location.origin}${path}` : path;
    setCopyFailed(false);
    try {
      await navigator.clipboard.writeText(url);
      setCopiedLink(true);
      setTimeout(() => setCopiedLink(false), 2000);
    } catch {
      setCopiedLink(false);
      setCopyFailed(true);
      setTimeout(() => setCopyFailed(false), 3000);
    }
  };

  const radio = (value: "MEMBERS" | "STAFF", label: string, hint: string) => (
    <label className="flex min-h-12 cursor-pointer items-start gap-3 rounded-lg border border-border bg-background p-3">
      <input
        type="radio"
        name={`who-${festival.slug}`}
        checked={who === value}
        onChange={() => setWho(value)}
        className="mt-1 h-5 w-5"
      />
      <span>
        <span className="block text-sm font-semibold">{label}</span>
        <span className="block text-sm text-muted-foreground">{hint}</span>
      </span>
    </label>
  );

  return (
    <div className="space-y-3 rounded-lg border border-border p-4">
      <h3 className="font-heading text-base font-bold">{t("settingsTitle")}</h3>
      <div className="space-y-2 rounded-lg border border-border bg-muted/20 p-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block space-y-1">
            <span className="text-base font-semibold">{t("maxSportsLabel")}</span>
            <input
              type="number"
              inputMode="numeric"
              min={1}
              max={50}
              step={1}
              value={maxSports}
              onChange={(e) => setMaxSports(e.target.value)}
              className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
            />
          </label>
          <label className="block space-y-1">
            <span className="text-base font-semibold">{t("maxCulturalLabel")}</span>
            <input
              type="number"
              inputMode="numeric"
              min={1}
              max={50}
              step={1}
              value={maxCultural}
              onChange={(e) => setMaxCultural(e.target.value)}
              className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
            />
          </label>
          <label className="block space-y-1 sm:col-span-2">
            <span className="text-base font-semibold">{t("maxTotalLabel")}</span>
            <input
              type="number"
              inputMode="numeric"
              min={1}
              max={50}
              step={1}
              value={maxTotal}
              onChange={(e) => setMaxTotal(e.target.value)}
              className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
            />
          </label>
        </div>
        <p className="text-sm text-muted-foreground">{t("capsHint")}</p>
      </div>
      <details className="group rounded-lg border border-border bg-muted/20">
        <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between gap-2 px-4 py-2 text-base font-semibold [&::-webkit-details-marker]:hidden">
          <span>
            <span className="block">{t("advancedTitle")}</span>
            <span className="block text-sm font-normal text-muted-foreground">
              {t("advancedHint")}
            </span>
          </span>
          <ChevronDown
            className="h-5 w-5 shrink-0 text-muted-foreground transition-transform group-open:rotate-180"
            aria-hidden="true"
          />
        </summary>
        <div className="space-y-3 border-t border-border p-3">
          {radio("MEMBERS", t("whoMembers"), t("whoMembersHint"))}
          {radio("STAFF", t("whoStaff"), t("whoStaffHint"))}
          <div className="space-y-2">
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block space-y-1">
                <span className="text-sm font-semibold">{t("opensLabel")}</span>
                <input
                  type="datetime-local"
                  value={opens}
                  onChange={(e) => setOpens(e.target.value)}
                  className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-sm font-semibold">{t("closesLabel")}</span>
                <input
                  type="date"
                  value={closes}
                  onChange={(e) => setCloses(e.target.value)}
                  className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                />
              </label>
            </div>
            <p className="text-sm text-muted-foreground">{t("datesHint")}</p>
          </div>
          {Boolean(festival.public_intake_open) && slug && (
            <div className="space-y-1.5 rounded-lg border border-primary/30 bg-primary/5 p-3">
              <p className="text-sm font-semibold">{tIntake("publicToggleTitle")}</p>
              <div className="flex min-w-0 max-w-full flex-wrap items-center gap-2">
                <code className="max-w-full break-all rounded bg-background px-2.5 py-1.5 text-sm">
                  {localePrefix}/events/{slug}/digitize
                </code>
                <button
                  type="button"
                  onClick={() => void copyRegisterLink()}
                  className="min-h-12 rounded-lg border border-border bg-background px-3 text-sm font-semibold hover:border-primary"
                >
                  {copiedLink ? tIntake("copied") : tIntake("copyLink")}
                </button>
              </div>
              {copyFailed && (
                <p role="alert" className="text-sm font-medium text-rose-700 dark:text-rose-300">
                  {tIntake("copyFailed")}
                </p>
              )}
            </div>
          )}
        </div>
      </details>
      <button
        type="button"
        disabled={busy}
        onClick={save}
        className="min-h-12 w-full rounded-lg bg-primary px-4 font-semibold text-primary-foreground disabled:opacity-60 sm:w-auto"
      >
        {t("saveSettings")}
      </button>
    </div>
  );
}
