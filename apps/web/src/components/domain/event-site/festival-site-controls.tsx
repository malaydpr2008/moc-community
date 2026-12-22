"use client";

import * as React from "react";
import { Star } from "lucide-react";
import { useTranslations } from "next-intl";

import { BilingualField, hasOneOfTwo } from "@/components/domain/bilingual-field";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { makeFestivalCurrent, updateFestivalForm } from "@/lib/events/api";
import { mediaPath } from "@/lib/site/shared";
import type { FestivalDetail } from "@moc-community/api-client";
import type { LocalFestivalRecord } from "@/lib/offline/db";

const MAX_IMAGE_BYTES = 5 * 1024 * 1024;

/**
 * For Organizers: make the event the current one on the site, and set its short name and cover
 * (spec 015 FR-001, T013). The site's menus pick up a change within a minute.
 */
export function FestivalSiteControls({
  festival,
  onChanged,
}: {
  festival: LocalFestivalRecord | FestivalDetail;
  onChanged: (message: string | null, error?: string | null) => Promise<void> | void;
}) {
  const t = useTranslations("siteControls");
  const tBi = useTranslations("bilingual");
  const [title, setTitle] = React.useState(festival.title ?? "");
  const [titleHi, setTitleHi] = React.useState(festival.title_hi ?? "");
  const [venue, setVenue] = React.useState(festival.venue ?? "");
  const [venueHi, setVenueHi] = React.useState(festival.venue_hi ?? "");
  const [startDate, setStartDate] = React.useState(festival.start_date ?? "");
  const [endDate, setEndDate] = React.useState(festival.end_date ?? "");
  const [description, setDescription] = React.useState(festival.description ?? "");
  const [descriptionHi, setDescriptionHi] = React.useState(festival.description_hi ?? "");
  const [shortName, setShortName] = React.useState(festival.short_name ?? "");
  const [shortNameHi, setShortNameHi] = React.useState(festival.short_name_hi ?? "");
  const [cover, setCover] = React.useState<File | null>(null);
  const [busy, setBusy] = React.useState(false);

  React.useEffect(() => {
    setTitle(festival.title ?? "");
    setTitleHi(festival.title_hi ?? "");
    setVenue(festival.venue ?? "");
    setVenueHi(festival.venue_hi ?? "");
    setStartDate(festival.start_date ?? "");
    setEndDate(festival.end_date ?? "");
    setDescription(festival.description ?? "");
    setDescriptionHi(festival.description_hi ?? "");
    setShortName(festival.short_name ?? "");
    setShortNameHi(festival.short_name_hi ?? "");
  }, [
    festival.slug,
    festival.title,
    festival.title_hi,
    festival.venue,
    festival.venue_hi,
    festival.start_date,
    festival.end_date,
    festival.description,
    festival.description_hi,
    festival.short_name,
    festival.short_name_hi,
  ]);

  const toggleCurrent = async () => {
    if (!festival.slug) return;
    setBusy(true);
    const res = await makeFestivalCurrent(festival.slug, !festival.is_current);
    setBusy(false);
    await onChanged(res.ok ? (festival.is_current ? t("currentRemoved") : t("currentSet")) : null, res.error);
  };

  const saveDetails = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!festival.slug) return;
    if (!hasOneOfTwo(title, titleHi)) {
      await onChanged(null, tBi("needOne"));
      return;
    }
    if (cover && cover.size > MAX_IMAGE_BYTES) {
      await onChanged(null, t("imageTooLarge"));
      return;
    }
    if (startDate && endDate && endDate < startDate) {
      await onChanged(null, t("endBeforeStart"));
      return;
    }
    const form = new FormData();
    form.append("title", title.trim());
    form.append("title_hi", titleHi.trim());
    form.append("venue", venue.trim());
    form.append("venue_hi", venueHi.trim());
    // An empty date is sent as "" and stored as no date.
    form.append("start_date", startDate);
    form.append("end_date", endDate);
    form.append("description", description.trim());
    form.append("description_hi", descriptionHi.trim());
    form.append("short_name", shortName.trim());
    form.append("short_name_hi", shortNameHi.trim());
    if (cover) form.append("cover", cover);
    setBusy(true);
    const res = await updateFestivalForm(festival.slug, form);
    setBusy(false);
    if (res.ok) setCover(null);
    await onChanged(res.ok ? t("saved") : null, res.error);
  };

  const coverUrl = mediaPath(festival.cover_url);

  return (
    <div className="space-y-4 border-t border-border pt-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-sm">
          <p className="font-semibold">{festival.is_current ? t("isCurrent") : t("notCurrent")}</p>
          <p className="text-xs text-muted-foreground">{t("currentHint")}</p>
        </div>
        <button
          type="button"
          disabled={busy || (!festival.is_published && !festival.is_current)}
          onClick={() => void toggleCurrent()}
          className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold hover:bg-secondary disabled:opacity-50"
        >
          <Star className={festival.is_current ? "h-4 w-4 fill-amber-400 text-amber-500" : "h-4 w-4"} />
          {festival.is_current ? t("removeCurrent") : t("makeCurrent")}
        </button>
      </div>
      {!festival.is_published && <p className="text-xs text-muted-foreground">{t("publishFirst")}</p>}

      <form onSubmit={saveDetails} className="grid gap-3 sm:grid-cols-2">
        <BilingualField
          id="fest-title"
          className="sm:col-span-2"
          label={t("title")}
          maxLength={160}
          en={title}
          hi={titleHi}
          onEn={setTitle}
          onHi={setTitleHi}
        />
        <div className="space-y-1.5">
          <Label htmlFor="fest-start">{t("startDate")}</Label>
          <Input
            id="fest-start"
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="fest-end">{t("endDate")}</Label>
          <Input
            id="fest-end"
            type="date"
            min={startDate || undefined}
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
          />
          <p className="text-xs text-muted-foreground">{t("endDateHint")}</p>
        </div>
        <BilingualField
          id="fest-venue"
          className="sm:col-span-2"
          label={t("venue")}
          maxLength={200}
          en={venue}
          hi={venueHi}
          onEn={setVenue}
          onHi={setVenueHi}
        />
        <BilingualField
          id="fest-description"
          className="sm:col-span-2"
          label={t("description")}
          multiline
          en={description}
          hi={descriptionHi}
          onEn={setDescription}
          onHi={setDescriptionHi}
        />
        <BilingualField
          id="fest-short-name"
          className="sm:col-span-2"
          label={t("shortName")}
          hint={t("shortNameHint")}
          maxLength={40}
          en={shortName}
          hi={shortNameHi}
          onEn={setShortName}
          onHi={setShortNameHi}
        />
        <div className="space-y-1.5 sm:col-span-2">
          <Label htmlFor="fest-cover">{t("cover")}</Label>
          {coverUrl && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={coverUrl} alt="" className="aspect-[16/5] w-full rounded-lg object-cover" />
          )}
          <Input
            id="fest-cover"
            type="file"
            accept="image/*"
            onChange={(e) => setCover(e.target.files?.[0] ?? null)}
          />
        </div>
        <div className="sm:col-span-2">
          <button
            type="submit"
            disabled={busy}
            className="inline-flex min-h-12 items-center rounded-lg bg-primary px-4 text-base font-semibold text-primary-foreground disabled:opacity-50"
          >
            {t("save")}
          </button>
        </div>
      </form>
    </div>
  );
}
