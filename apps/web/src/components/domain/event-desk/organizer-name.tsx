"use client";

import type { FestivalDetail } from "@moc-community/api-client";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { organizerChanged } from "@/components/domain/events/document-header";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { orOffline } from "@/lib/connection";
import { updateFestivalForm } from "@/lib/events/api";
import { mediaPath } from "@/lib/site/shared";

const MAX_IMAGE_BYTES = 5 * 1024 * 1024;

/** Whose event it is (spec 032): the name and the picture on its page and on every paper. */
export function OrganizerName({
  festival,
  slug,
  onSaved,
}: {
  festival: FestivalDetail;
  slug: string;
  onSaved: () => Promise<void>;
}) {
  const t = useTranslations("eventManager.organizer");
  const tSite = useTranslations("siteControls");
  const [nameEn, setNameEn] = useState(festival.organizer_name ?? "");
  const [nameHi, setNameHi] = useState(festival.organizer_name_hi ?? "");
  // Undefined: it stays as it is. Null: no picture any more.
  const [picture, setPicture] = useState<File | null>();
  // The field of the browser forgets a file only when it is a new field.
  const [field, setField] = useState(0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    setNameEn(festival.organizer_name ?? "");
    setNameHi(festival.organizer_name_hi ?? "");
  }, [festival.id, festival.organizer_name, festival.organizer_name_hi]);

  const save = async () => {
    if (!slug || saving) return;
    setError(null);
    setNotice(null);
    if (picture && picture.size > MAX_IMAGE_BYTES) return setError(tSite("imageTooLarge"));
    const form = new FormData();
    form.append("organizer_name", nameEn.trim());
    form.append("organizer_name_hi", nameHi.trim());
    if (picture !== undefined) form.append("organizer_logo", picture ?? "");
    setSaving(true);
    const res = await orOffline(updateFestivalForm(slug, form));
    setSaving(false);
    if (!res.ok) return setError(t(res.errorBody && "organizer_logo" in res.errorBody ? "pictureError" : "saveError"));
    organizerChanged(slug);
    setPicture(undefined);
    setField((n) => n + 1);
    setNotice(t("saved"));
    await onSaved();
  };

  const shown = picture === null ? null : mediaPath(festival.organizer_logo_url);

  return (
    <section className="space-y-5">
      <p className="text-base text-muted-foreground">{t("hint")}</p>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block space-y-1.5">
          <span className="text-base font-semibold">{t("nameHi")}</span>
          <input
            type="text"
            lang="hi"
            maxLength={200}
            value={nameHi}
            onChange={(e) => setNameHi(e.target.value)}
            className="min-h-12 w-full rounded-xl border border-border bg-background px-3 text-base"
          />
        </label>
        <label className="block space-y-1.5">
          <span className="text-base font-semibold">{t("nameEn")}</span>
          <input
            type="text"
            maxLength={200}
            value={nameEn}
            onChange={(e) => setNameEn(e.target.value)}
            className="min-h-12 w-full rounded-xl border border-border bg-background px-3 text-base"
          />
        </label>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="organizer-picture">{t("picture")}</Label>
        {shown && (
          <div className="flex flex-wrap items-center gap-3">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={shown} alt="" className="h-20 w-20 rounded-lg border border-border bg-white object-contain p-1" />
            <button
              type="button"
              onClick={() => {
                setPicture(null);
                setField((n) => n + 1);
              }}
              className="min-h-12 text-base font-semibold underline underline-offset-4"
            >
              {t("removePicture")}
            </button>
          </div>
        )}
        {picture === null && festival.organizer_logo_url && <p role="status">{t("removedNote")}</p>}
        <Input
          key={field}
          id="organizer-picture"
          type="file"
          accept="image/png,image/jpeg,image/webp"
          onChange={(e) => setPicture(e.target.files?.[0])}
        />
        <p className="text-base text-muted-foreground">{t("pictureHint")}</p>
      </div>
      {error ? (
        <p
          role="alert"
          className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-base font-medium text-destructive"
        >
          {error}
        </p>
      ) : null}
      {notice ? (
        <p
          role="status"
          className="rounded-lg bg-emerald-100 px-3 py-2 text-base font-medium text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
        >
          {notice}
        </p>
      ) : null}
      <button
        type="button"
        disabled={saving}
        onClick={() => void save()}
        className="min-h-12 w-full rounded-xl bg-foreground px-5 text-base font-bold text-background disabled:opacity-60 sm:w-auto"
      >
        {t(saving ? "saving" : "save")}
      </button>
    </section>
  );
}
