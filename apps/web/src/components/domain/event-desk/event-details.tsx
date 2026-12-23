"use client";

import type { FestivalDetail } from "@moc-community/api-client";
import { useTranslations } from "next-intl";
import * as React from "react";

import { BilingualField, hasOneOfTwo } from "@/components/domain/bilingual-field";
import { Do } from "@/components/domain/event-desk/bits";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { orOffline } from "@/lib/connection";
import { updateFestivalForm } from "@/lib/events/api";
import { mediaPath } from "@/lib/site/shared";

const MAX_IMAGE_BYTES = 5 * 1024 * 1024;

export type DetailsPart = "name" | "place" | "text";

const FIELDS = {
  name: ["title", "title_hi", "start_date", "end_date", "short_name", "short_name_hi"],
  place: ["venue", "venue_hi"],
  text: ["description", "description_hi"],
} as const;

/** One small form of the settings. It sends only its own fields, so it cannot undo another one. */
export function EventDetails({
  festival,
  part,
  onChanged,
}: {
  festival: FestivalDetail;
  part: DetailsPart;
  onChanged: (message: string | null, error?: string | null) => Promise<void> | void;
}) {
  const t = useTranslations("siteControls");
  const tBi = useTranslations("bilingual");
  const tDesk = useTranslations("desk");
  const [values, setValues] = React.useState<Record<string, string>>(() =>
    Object.fromEntries(FIELDS[part].map((f) => [f, String(festival[f] ?? "")])),
  );
  const [cover, setCover] = React.useState<File | null>(null);
  const [busy, setBusy] = React.useState(false);
  const set = (field: string) => (value: string) => setValues((old) => ({ ...old, [field]: value }));

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (part === "name") {
      if (!hasOneOfTwo(values.title, values.title_hi)) return void onChanged(null, tBi("needOne"));
      if (values.start_date && values.end_date && values.end_date < values.start_date) {
        return void onChanged(null, t("endBeforeStart"));
      }
    }
    if (cover && cover.size > MAX_IMAGE_BYTES) return void onChanged(null, t("imageTooLarge"));
    const form = new FormData();
    // An empty date is sent as "" and stored as no date.
    for (const field of FIELDS[part]) form.append(field, values[field].trim());
    if (cover) form.append("cover", cover);
    setBusy(true);
    const res = await orOffline(updateFestivalForm(festival.slug ?? "", form));
    setBusy(false);
    if (res.ok) setCover(null);
    await onChanged(res.ok ? t("saved") : null, res.ok ? null : res.status === 0 ? tDesk("offline") : res.error || tDesk("failed"));
  };

  const two = (field: string, label: string, more: { hint?: string; maxLength?: number; multiline?: boolean }) => (
    <BilingualField
      id={`fest-${field}`}
      label={label}
      {...more}
      en={values[field]}
      hi={values[`${field}_hi`]}
      onEn={set(field)}
      onHi={set(`${field}_hi`)}
    />
  );
  const day = (field: "start_date" | "end_date", label: string, min?: string) => (
    <div className="space-y-1.5">
      <Label htmlFor={`fest-${field}`}>{label}</Label>
      <Input id={`fest-${field}`} type="date" min={min || undefined} value={values[field]} onChange={(e) => set(field)(e.target.value)} />
    </div>
  );
  const coverUrl = mediaPath(festival.cover_url);

  return (
    <form onSubmit={(e) => void save(e)} className="space-y-4">
      {part === "name" && (
        <>
          {two("title", t("title"), { maxLength: 160 })}
          <div className="grid gap-3 sm:grid-cols-2">
            {day("start_date", t("startDate"))}
            {day("end_date", t("endDate"), values.start_date)}
          </div>
          <p className="text-muted-foreground">{t("endDateHint")}</p>
          {two("short_name", t("shortName"), { hint: t("shortNameHint"), maxLength: 40 })}
        </>
      )}
      {part === "place" && two("venue", t("venue"), { maxLength: 200 })}
      {part === "text" && (
        <>
          {two("description", t("description"), { multiline: true })}
          <div className="space-y-1.5">
            <Label htmlFor="fest-cover">{t("cover")}</Label>
            {coverUrl && (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={coverUrl} alt="" className="aspect-[16/5] w-full rounded-lg object-cover" />
            )}
            <Input id="fest-cover" type="file" accept="image/*" onChange={(e) => setCover(e.target.files?.[0] ?? null)} />
          </div>
        </>
      )}
      <Do type="submit" look="dark" disabled={busy}>
        {tDesk(busy ? "saving" : "save")}
      </Do>
    </form>
  );
}
