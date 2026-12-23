"use client";

import { apiFetch, type FestivalDetail, type NominationCategoryOption } from "@moc-community/api-client";
import { ExternalLink, Plus, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Link } from "@/i18n/routing";
import { toLocalInput } from "@/lib/entries";
const NOM_SLUG_RX = /^[a-z0-9][a-z0-9-]{0,59}$/;

function parseNominationCategories(raw: unknown): NominationCategoryOption[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === "object")
    .map((item) => ({
      slug: String(item.slug ?? ""),
      name: String(item.name ?? ""),
      name_hi: String(item.name_hi ?? ""),
    }));
}

/**
 * Spec 028 (US4 / T027): Festival Talent Felicitation Nominations settings.
 */
export function NominationSettings({
  festival,
  slug,
  onSaved,
}: {
  festival: FestivalDetail;
  slug: string;
  onSaved: () => Promise<void>;
}) {
  const t = useTranslations("nominationSettings");
  const tNom = useTranslations("talentNominations");

  const [open, setOpen] = useState(Boolean(festival.nominations_open));
  const [closeAt, setCloseAt] = useState(toLocalInput(festival.nominations_close_at));
  const [instrEn, setInstrEn] = useState(festival.nomination_instructions ?? "");
  const [instrHi, setInstrHi] = useState(festival.nomination_instructions_hi ?? "");
  const [categories, setCategories] = useState<NominationCategoryOption[]>(() =>
    parseNominationCategories(festival.nomination_categories),
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    setOpen(Boolean(festival.nominations_open));
    setCloseAt(toLocalInput(festival.nominations_close_at));
    setInstrEn(festival.nomination_instructions ?? "");
    setInstrHi(festival.nomination_instructions_hi ?? "");
    setCategories(parseNominationCategories(festival.nomination_categories));
  }, [
    festival.id,
    festival.nominations_open,
    festival.nominations_close_at,
    festival.nomination_instructions,
    festival.nomination_instructions_hi,
    festival.nomination_categories,
  ]);

  const handleSave = async () => {
    if (saving) return;
    setError(null);
    setNotice(null);

    const seen = new Set<string>();
    const cleaned: NominationCategoryOption[] = [];
    for (const c of categories) {
      const s = c.slug.trim().toLowerCase();
      const name = c.name.trim();
      const nameHi = c.name_hi.trim();
      if (!NOM_SLUG_RX.test(s) || seen.has(s) || (!name && !nameHi)) {
        setError(t("invalidCategoryError"));
        return;
      }
      seen.add(s);
      cleaned.push({ slug: s, name, name_hi: nameHi });
    }

    setSaving(true);
    try {
      const res = await apiFetch<FestivalDetail>(
        `/api/v1/festivals/${encodeURIComponent(slug)}/`,
        {
          method: "PATCH",
          body: JSON.stringify({
            nominations_open: open,
            nominations_close_at: closeAt ? new Date(closeAt).toISOString() : null,
            nomination_instructions: instrEn.trim(),
            nomination_instructions_hi: instrHi.trim(),
            nomination_categories: cleaned,
          }),
        },
      );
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
    <section className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <p className="text-base text-muted-foreground">{t("description")}</p>
        </div>
        {festival.nominations_open ? (
          <Link
            href={`/events/${slug}/nominations`}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-primary px-4 text-base font-semibold text-primary hover:bg-primary/5"
          >
            <ExternalLink className="h-4 w-4 shrink-0" aria-hidden="true" />
            {tNom("openLink")}
          </Link>
        ) : null}
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-xl border border-border bg-background p-3 text-base font-semibold text-foreground">
          <input
            type="checkbox"
            checked={open}
            onChange={(e) => setOpen(e.target.checked)}
            className="h-5 w-5 shrink-0"
          />
          <span>{t("openToggle")}</span>
        </label>

        <label className="block space-y-1">
          <span className="text-base font-semibold text-foreground">
            {t("closeAtLabel")}
          </span>
          <input
            type="datetime-local"
            value={closeAt}
            onChange={(e) => setCloseAt(e.target.value)}
            className="min-h-12 w-full rounded-xl border border-border bg-background px-3 text-base"
          />
        </label>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block space-y-1">
          <span className="text-base font-semibold text-foreground">
            {t("instructionsEnLabel")}
          </span>
          <textarea
            rows={2}
            value={instrEn}
            onChange={(e) => setInstrEn(e.target.value)}
            className="min-h-20 w-full rounded-xl border border-border bg-background px-3 py-2 text-base"
          />
        </label>
        <label className="block space-y-1">
          <span className="text-base font-semibold text-foreground">
            {t("instructionsHiLabel")}
          </span>
          <textarea
            rows={2}
            value={instrHi}
            onChange={(e) => setInstrHi(e.target.value)}
            className="min-h-20 w-full rounded-xl border border-border bg-background px-3 py-2 text-base"
          />
        </label>
      </div>

      <div className="space-y-3 border-t border-border pt-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <p className="text-base font-semibold text-foreground">
              {t("categoriesHeading")}
            </p>
            <p className="text-base text-muted-foreground">{t("categoriesHint")}</p>
          </div>
          <button
            type="button"
            disabled={categories.length >= 30}
            onClick={() =>
              setCategories((prev) => [...prev, { slug: "", name: "", name_hi: "" }])
            }
            className="inline-flex min-h-12 items-center gap-1.5 rounded-xl border border-border bg-background px-4 text-base font-semibold hover:border-primary disabled:opacity-50"
          >
            <Plus className="h-4 w-4 shrink-0" aria-hidden="true" />
            {t("addCategory")}
          </button>
        </div>

        {categories.map((cat, idx) => (
          <div
            key={idx}
            className="grid gap-2 rounded-xl border border-border bg-background p-3 sm:grid-cols-[1fr_1fr_1fr_auto]"
          >
            <input
              type="text"
              placeholder={t("categorySlugLabel")}
              value={cat.slug}
              onChange={(e) =>
                setCategories((prev) =>
                  prev.map((c, i) => (i === idx ? { ...c, slug: e.target.value } : c)),
                )
              }
              className="min-h-12 rounded-lg border border-border bg-card px-3 text-base"
            />
            <input
              type="text"
              placeholder={t("categoryNameEnLabel")}
              value={cat.name}
              onChange={(e) =>
                setCategories((prev) =>
                  prev.map((c, i) => (i === idx ? { ...c, name: e.target.value } : c)),
                )
              }
              className="min-h-12 rounded-lg border border-border bg-card px-3 text-base"
            />
            <input
              type="text"
              placeholder={t("categoryNameHiLabel")}
              value={cat.name_hi}
              onChange={(e) =>
                setCategories((prev) =>
                  prev.map((c, i) => (i === idx ? { ...c, name_hi: e.target.value } : c)),
                )
              }
              className="min-h-12 rounded-lg border border-border bg-card px-3 text-base"
            />
            <button
              type="button"
              aria-label={t("removeCategory")}
              onClick={() => setCategories((prev) => prev.filter((_, i) => i !== idx))}
              className="inline-flex min-h-12 items-center justify-center rounded-lg border border-border px-3 text-base text-muted-foreground hover:border-destructive hover:text-destructive"
            >
              <Trash2 className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        ))}
      </div>

      {error ? (
        <p role="alert" className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-base font-medium text-destructive">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p role="status" className="rounded-lg bg-emerald-100 px-3 py-2 text-base font-medium text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
          {notice}
        </p>
      ) : null}

      <button
        type="button"
        disabled={saving}
        onClick={() => void handleSave()}
        className="min-h-12 w-full rounded-xl bg-foreground px-5 text-base font-bold text-background disabled:opacity-60 sm:w-auto"
      >
        {saving ? t("saving") : t("saveButton")}
      </button>
    </section>
  );
}
