"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { updateFestival } from "@/lib/events/api";
import { toLocalInput } from "@/lib/entries";

type Fest = {
  slug: string;
  who_can_join?: "MEMBERS" | "STAFF";
  entries_open_at?: string | null;
  entries_close_at?: string | null;
};

/** Spec 011 Part B: who may join the event's groups, and when entries open and close. */
export function EntrySettings({
  festival,
  onChanged,
}: {
  festival: Fest;
  onChanged: (message: string | null, error?: string | null) => void | Promise<void>;
}) {
  const t = useTranslations("join");
  const [who, setWho] = useState<"MEMBERS" | "STAFF">(festival.who_can_join ?? "MEMBERS");
  const [opens, setOpens] = useState(toLocalInput(festival.entries_open_at));
  const [closes, setCloses] = useState(toLocalInput(festival.entries_close_at));
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setWho(festival.who_can_join ?? "MEMBERS");
    setOpens(toLocalInput(festival.entries_open_at));
    setCloses(toLocalInput(festival.entries_close_at));
  }, [festival.slug, festival.who_can_join, festival.entries_open_at, festival.entries_close_at]);

  const save = async () => {
    if (opens && closes && closes < opens) {
      await onChanged(null, t("error.close_before_open"));
      return;
    }
    setBusy(true);
    const res = await updateFestival(festival.slug, {
      who_can_join: who,
      entries_open_at: opens ? new Date(opens).toISOString() : null,
      entries_close_at: closes ? new Date(closes).toISOString() : null,
    });
    setBusy(false);
    if (res.ok) await onChanged(t("settingsSaved"));
    else await onChanged(null, t("error.failed"));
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
      {radio("MEMBERS", t("whoMembers"), t("whoMembersHint"))}
      {radio("STAFF", t("whoStaff"), t("whoStaffHint"))}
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
            type="datetime-local"
            value={closes}
            onChange={(e) => setCloses(e.target.value)}
            className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
          />
        </label>
      </div>
      <p className="text-sm text-muted-foreground">{t("datesHint")}</p>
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
