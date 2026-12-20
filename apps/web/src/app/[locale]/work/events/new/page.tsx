"use client";

import { ArrowLeft, CalendarPlus } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { BilingualField, hasOneOfTwo } from "@/components/domain/bilingual-field";
import { Link, useRouter } from "@/i18n/routing";
import { createFestival, fetchLibrary } from "@/lib/events/api";
import type { EventTypeItem } from "@/lib/library";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const input = "min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base";

/** Spec 022 C2: fast 1-step Create Event form opening directly into the Event Manager Lists tab. */
export default function NewEventPage() {
  const t = useTranslations("newEventSimple");
  const tHelper = useTranslations("eventHelper");
  const locale = useLocale();
  const router = useRouter();

  const [types, setTypes] = useState<EventTypeItem[]>([]);
  const [title, setTitle] = useState("");
  const [titleHi, setTitleHi] = useState("");
  const [typeId, setTypeId] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [venue, setVenue] = useState("");
  const [venueHi, setVenueHi] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void fetchLibrary<EventTypeItem>("event-types").then((r) => r.ok && r.data && setTypes(r.data));
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!hasOneOfTwo(title, titleHi)) {
      setError(tHelper("needName"));
      return;
    }
    if (start && end && end < start) {
      setError(tHelper("endBeforeStart"));
      return;
    }
    setBusy(true);
    setError(null);
    const res = await createFestival({
      title: title.trim(),
      title_hi: titleHi.trim(),
      event_type_id: typeId || null,
      start_date: start || null,
      end_date: end || null,
      venue: venue.trim(),
      venue_hi: venueHi.trim(),
      is_published: false,
      setup_step: 0,
    });
    setBusy(false);
    if (!res.ok || !res.data?.slug) {
      setError(res.status === 403 ? tHelper("noRights") : tHelper("saveFailed"));
      return;
    }
    router.replace(`/work/events/${res.data.slug}?tab=lists`);
  };

  return (
    <form onSubmit={(e) => void handleSubmit(e)} className="mx-auto max-w-2xl space-y-5 pb-8">
      <Link
        href="/work/events"
        className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {tHelper("backToEvents")}
      </Link>

      <div>
        <h1 className="font-heading text-2xl font-extrabold tracking-tight">{t("title")}</h1>
        <p className="mt-1 text-base text-muted-foreground">{t("subtitle")}</p>
      </div>

      <div className="space-y-4 rounded-2xl border border-border bg-card p-5">
        <BilingualField
          id="new-event-title"
          label={tHelper("nameLabel")}
          en={title}
          hi={titleHi}
          onEn={setTitle}
          onHi={setTitleHi}
        />

        {types.length > 0 && (
          <div className="space-y-2">
            <p className="text-sm font-semibold">{tHelper("typeLabel")}</p>
            <div className="flex flex-wrap gap-2">
              {types.map((et) => (
                <button
                  key={et.id}
                  type="button"
                  aria-pressed={typeId === et.id}
                  onClick={() => setTypeId(typeId === et.id ? "" : et.id)}
                  className={cn(
                    "inline-flex min-h-11 items-center gap-1.5 rounded-full border px-4 text-sm font-semibold",
                    typeId === et.id
                      ? "border-primary bg-primary text-primary-foreground"
                      : "border-border bg-background hover:border-primary",
                  )}
                >
                  {et.icon && <span aria-hidden>{et.icon}</span>}
                  {pickField(locale, et, "name")}
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block space-y-1">
            <span className="text-sm font-semibold">{tHelper("startLabel")}</span>
            <input type="date" className={input} value={start} onChange={(e) => setStart(e.target.value)} />
          </label>
          <label className="block space-y-1">
            <span className="text-sm font-semibold">{tHelper("endLabel")}</span>
            <input type="date" className={input} value={end} onChange={(e) => setEnd(e.target.value)} />
          </label>
        </div>

        <BilingualField
          id="new-event-venue"
          label={tHelper("venueLabel")}
          en={venue}
          hi={venueHi}
          onEn={setVenue}
          onHi={setVenueHi}
        />

        {error && (
          <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 text-sm font-semibold text-destructive">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={busy}
          className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-lg bg-primary px-5 text-base font-bold text-primary-foreground disabled:opacity-50"
        >
          <CalendarPlus className="h-5 w-5" />
          {t("createAndOpenLists")}
        </button>
      </div>
    </form>
  );
}
