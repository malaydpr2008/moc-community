"use client";

import { apiFetch, type FestivalDetail } from "@moc-community/api-client";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

/** Whose event it is (spec 032): the name on every paper. */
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
  const [nameEn, setNameEn] = useState(festival.organizer_name ?? "");
  const [nameHi, setNameHi] = useState(festival.organizer_name_hi ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    setNameEn(festival.organizer_name ?? "");
    setNameHi(festival.organizer_name_hi ?? "");
  }, [festival.id, festival.organizer_name, festival.organizer_name_hi]);

  const save = async () => {
    if (!slug || saving) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiFetch<FestivalDetail>(`/api/v1/festivals/${encodeURIComponent(slug)}/`, {
        method: "PATCH",
        body: JSON.stringify({ organizer_name: nameEn.trim(), organizer_name_hi: nameHi.trim() }),
      });
      if (!res.ok) {
        setError(t("saveError"));
        return;
      }
      setNotice(t("saved"));
      await onSaved();
    } catch {
      setError(t("saveError"));
    } finally {
      setSaving(false);
    }
  };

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
