"use client";

import type { ActivityType, FestivalDetail } from "@moc-community/api-client";
import { ArrowLeft, Check } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { BilingualField, hasOneOfTwo } from "@/components/domain/bilingual-field";
import { ShareButton } from "@/components/domain/ShareButton";
import { Link, useRouter } from "@/i18n/routing";
import { toLocalInput } from "@/lib/entries";
import { afterStep, HELPER_STEPS, limitValue } from "@/lib/event-helper";
import {
  createFestival,
  fetchFestivalDetail,
  fetchLibrary,
  setActivityGroups,
  setEventActivities,
  updateCategory,
  updateFestival,
} from "@/lib/events/api";
import { divisionRule, type Division, type EventTypeItem } from "@/lib/library";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const input = "min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base";
const primary =
  "inline-flex min-h-12 items-center justify-center gap-2 rounded-lg bg-primary px-5 font-semibold text-primary-foreground disabled:opacity-60";
const quiet =
  "inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border bg-card px-5 font-semibold";

type Module = FestivalDetail["modules"][number];

/** Spec 011 Part D: the New event helper, five short steps; the draft is saved after each. */
export function EventHelper({ slug, step }: { slug: string | null; step: number }) {
  const t = useTranslations("eventHelper");
  const tLib = useTranslations("library");
  const tJoin = useTranslations("join");
  const locale = useLocale();
  const router = useRouter();

  const [festival, setFestival] = useState<FestivalDetail | null>(null);
  const [types, setTypes] = useState<EventTypeItem[]>([]);
  const [activities, setActivities] = useState<ActivityType[]>([]);
  const [divisions, setDivisions] = useState<Division[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  // Step 1
  const [title, setTitle] = useState("");
  const [titleHi, setTitleHi] = useState("");
  const [typeId, setTypeId] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [venue, setVenue] = useState("");
  const [venueHi, setVenueHi] = useState("");
  const [about, setAbout] = useState("");
  const [aboutHi, setAboutHi] = useState("");
  // Step 2
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  // Step 3: module id -> division ids
  const [groupTicks, setGroupTicks] = useState<Record<string, Set<string>>>({});
  // Step 4
  const [who, setWho] = useState<"MEMBERS" | "STAFF">("MEMBERS");
  const [opens, setOpens] = useState("");
  const [closes, setCloses] = useState("");
  const [limits, setLimits] = useState<Record<string, string>>({});

  const load = useCallback(async () => {
    if (!slug) return;
    const res = await fetchFestivalDetail(slug);
    if (!res.ok || !res.data) {
      setError(t("notFound"));
      return;
    }
    const f = res.data;
    setFestival(f);
    setTitle(f.title ?? "");
    setTitleHi(f.title_hi ?? "");
    setStart(f.start_date ?? "");
    setEnd(f.end_date ?? "");
    setVenue(f.venue ?? "");
    setVenueHi(f.venue_hi ?? "");
    setAbout(f.description ?? "");
    setAboutHi(f.description_hi ?? "");
    setWho((f.who_can_join as "MEMBERS" | "STAFF") ?? "MEMBERS");
    setOpens(toLocalInput(f.entries_open_at));
    setCloses(toLocalInput(f.entries_close_at));
    setTicked(new Set(f.modules.map((m) => m.activity_type_id).filter((x): x is string => Boolean(x))));
    const ticks: Record<string, Set<string>> = {};
    const lim: Record<string, string> = {};
    for (const m of f.modules) {
      ticks[m.id] = new Set(
        (m.categories ?? []).map((c) => c.division_id).filter((x): x is string => Boolean(x)),
      );
      for (const c of m.categories ?? []) lim[c.id] = c.max_participants ? String(c.max_participants) : "";
    }
    setGroupTicks(ticks);
    setLimits(lim);
  }, [slug, t]);

  useEffect(() => {
    void load();
  }, [load, step]);

  useEffect(() => {
    void fetchLibrary<EventTypeItem>("event-types").then((r) => r.ok && r.data && setTypes(r.data));
    void fetchLibrary<ActivityType>("activities").then((r) => r.ok && r.data && setActivities(r.data));
    void fetchLibrary<Division>("divisions").then((r) => r.ok && r.data && setDivisions(r.data));
  }, []);

  useEffect(() => {
    if (festival && types.length) setTypeId(types.find((x) => x.slug === festival.event_type?.slug)?.id ?? "");
  }, [festival, types]);

  const go = (next: number) => {
    setNote(null);
    setError(null);
    if (!slug) return;
    if (next === 0) router.push(`/work/events/${slug}`);
    else router.push(`/work/events/${slug}/setup?step=${next}`);
  };

  const saveStepAndGo = async (next: number) => {
    if (!slug) return;
    const res = await updateFestival(slug, { setup_step: next });
    if (!res.ok) {
      setError(t("saveFailed"));
      return;
    }
    go(next);
  };

  // --- Step actions ---
  const saveBasics = async () => {
    if (!hasOneOfTwo(title, titleHi)) {
      setError(t("needName"));
      return;
    }
    if (start && end && end < start) {
      setError(t("endBeforeStart"));
      return;
    }
    setBusy(true);
    setError(null);
    const basics = {
      title: title.trim(),
      title_hi: titleHi.trim(),
      start_date: start || null,
      end_date: end || null,
      venue: venue.trim(),
      venue_hi: venueHi.trim(),
      description: about.trim(),
      description_hi: aboutHi.trim(),
      event_type_id: typeId || null,
    };
    if (!slug) {
      const res = await createFestival({ ...basics, is_published: false, setup_step: 2 });
      setBusy(false);
      if (!res.ok || !res.data) {
        setError(res.status === 403 ? t("noRights") : t("saveFailed"));
        return;
      }
      router.replace(`/work/events/${res.data.slug}/setup?step=2`);
      return;
    }
    const res = await updateFestival(slug, { ...basics, setup_step: afterStep(1) });
    setBusy(false);
    if (!res.ok) {
      setError(t("saveFailed"));
      return;
    }
    go(2);
  };

  const saveActivities = async () => {
    if (!slug) return;
    setBusy(true);
    const res = await setEventActivities(slug, [...ticked]);
    setBusy(false);
    if (!res.ok || !res.data) {
      setError(t("saveFailed"));
      return;
    }
    if (res.data.kept.length) {
      setNote(t("kept", { names: res.data.kept.join(", ") }));
      await load();
      return;
    }
    await saveStepAndGo(afterStep(2));
  };

  const saveGroups = async () => {
    if (!festival || !slug) return;
    setBusy(true);
    const kept: string[] = [];
    for (const m of festival.modules) {
      const ids = [...(groupTicks[m.id] ?? new Set<string>())];
      const res = await setActivityGroups(m.id, ids);
      if (!res.ok || !res.data) {
        setBusy(false);
        setError(t("saveFailed"));
        return;
      }
      kept.push(...res.data.kept);
    }
    setBusy(false);
    if (kept.length) {
      setNote(t("kept", { names: kept.join(", ") }));
      await load();
      return;
    }
    await saveStepAndGo(afterStep(3));
  };

  const saveEntries = async () => {
    if (!festival || !slug) return;
    if (opens && closes && closes < opens) {
      setError(tJoin("error.close_before_open"));
      return;
    }
    setBusy(true);
    const res = await updateFestival(slug, {
      who_can_join: who,
      entries_open_at: opens ? new Date(opens).toISOString() : null,
      entries_close_at: closes ? new Date(closes).toISOString() : null,
      setup_step: afterStep(4),
    });
    if (!res.ok) {
      setBusy(false);
      setError(t("saveFailed"));
      return;
    }
    for (const m of festival.modules) {
      for (const c of m.categories ?? []) {
        const wanted = limitValue(limits[c.id] ?? "");
        if (wanted !== (c.max_participants ?? null)) {
          await updateCategory(c.id, { max_participants: wanted });
        }
      }
    }
    setBusy(false);
    go(5);
  };

  const publish = async () => {
    if (!slug) return;
    setBusy(true);
    const res = await updateFestival(slug, {
      is_published: true,
      status: "OPEN_FOR_REGISTRATION",
      setup_step: 0,
    });
    setBusy(false);
    if (!res.ok) {
      setError(t("saveFailed"));
      return;
    }
    await load();
    setNote(t("publishedNote"));
  };

  // --- Rendering ---
  const stepName = HELPER_STEPS[step - 1];
  const tickBox = (on: boolean) => (
    <span
      className={cn(
        "flex h-6 w-6 shrink-0 items-center justify-center rounded border",
        on ? "border-primary bg-primary text-primary-foreground" : "border-border bg-background",
      )}
    >
      {on && <Check className="h-4 w-4" />}
    </span>
  );
  const groupLabel = (d: Division) => {
    const r = divisionRule(d);
    return `${pickField(locale, d, "name")} · ${tLib(`ageRule.${r.age}`, { min: r.min ?? 0, max: r.max ?? 0 })} · ${tLib(
      `genderOpt.${r.gender || "ANY"}`,
    )}`;
  };
  const modules: Module[] = festival?.modules ?? [];
  const groupsCount = modules.reduce((n, m) => n + (m.categories?.length ?? 0), 0);

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <Link
        href="/work/events"
        className="inline-flex min-h-12 items-center gap-1.5 text-sm font-semibold text-muted-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("backToEvents")}
      </Link>
      <div>
        <p className="text-sm font-semibold text-primary">
          {t("stepOf", { step, total: HELPER_STEPS.length })} · {t(`step.${stepName}`)}
        </p>
        <h1 className="text-2xl font-extrabold tracking-tight">
          {slug ? pickField(locale, festival ?? { title, title_hi: titleHi }, "title") || t("newEvent") : t("newEvent")}
        </h1>
        <p className="text-sm text-muted-foreground">{t(`help.${stepName}`)}</p>
        <ol className="mt-3 grid grid-cols-5 gap-1" aria-hidden="true">
          {HELPER_STEPS.map((s, i) => (
            <li key={s} className={cn("h-2 rounded-full", i < step ? "bg-primary" : "bg-muted")} />
          ))}
        </ol>
      </div>

      {step === 1 && (
        <div className="space-y-4">
          <BilingualField id="ev-title" label={t("name")} maxLength={160} en={title} hi={titleHi} onEn={setTitle} onHi={setTitleHi} />
          <label className="block space-y-1">
            <span className="text-sm font-semibold">{t("kind")}</span>
            <select value={typeId} onChange={(e) => setTypeId(e.target.value)} className={input}>
              <option value="">{t("kindNone")}</option>
              {types.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.icon ? `${x.icon} ` : ""}
                  {pickField(locale, x, "name")}
                </option>
              ))}
            </select>
          </label>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block space-y-1">
              <span className="text-sm font-semibold">{t("startDate")}</span>
              <input type="date" value={start} onChange={(e) => setStart(e.target.value)} className={input} />
            </label>
            <label className="block space-y-1">
              <span className="text-sm font-semibold">{t("endDate")}</span>
              <input type="date" value={end} onChange={(e) => setEnd(e.target.value)} className={input} />
            </label>
          </div>
          <BilingualField id="ev-venue" label={t("place")} maxLength={200} en={venue} hi={venueHi} onEn={setVenue} onHi={setVenueHi} />
          <BilingualField id="ev-about" label={t("about")} multiline en={about} hi={aboutHi} onEn={setAbout} onHi={setAboutHi} />
          <p className="text-sm text-muted-foreground">{t("coverLater")}</p>
          <button type="button" disabled={busy} onClick={saveBasics} className={cn(primary, "w-full sm:w-auto")}>
            {t("saveNext")}
          </button>
        </div>
      )}

      {step === 2 && (
        <div className="space-y-4">
          <div className="grid gap-2 sm:grid-cols-2">
            {activities.map((a) => {
              const on = ticked.has(a.id);
              return (
                <button
                  key={a.id}
                  type="button"
                  aria-pressed={on}
                  onClick={() =>
                    setTicked((old) => {
                      const next = new Set(old);
                      if (next.has(a.id)) next.delete(a.id);
                      else next.add(a.id);
                      return next;
                    })
                  }
                  className={cn(
                    "flex min-h-14 items-center gap-3 rounded-lg border p-3 text-left",
                    on ? "border-primary bg-primary/5" : "border-border bg-card",
                  )}
                >
                  {tickBox(on)}
                  <span className="font-semibold">
                    {a.icon ? `${a.icon} ` : ""}
                    {pickField(locale, a, "name")}
                  </span>
                </button>
              );
            })}
          </div>
          <p className="text-sm text-muted-foreground">{t("noneOk")}</p>
          <StepButtons busy={busy} onBack={() => go(1)} onNext={saveActivities} t={t} />
        </div>
      )}

      {step === 3 && (
        <div className="space-y-4">
          {modules.length === 0 && <p className="text-sm text-muted-foreground">{t("noActivities")}</p>}
          {modules.map((m) => (
            <fieldset key={m.id} className="space-y-2 rounded-xl border border-border bg-card p-4">
              <legend className="px-1 font-heading text-base font-bold">{pickField(locale, m, "name")}</legend>
              {divisions.map((d) => {
                const on = groupTicks[m.id]?.has(d.id) ?? false;
                return (
                  <button
                    key={d.id}
                    type="button"
                    aria-pressed={on}
                    onClick={() =>
                      setGroupTicks((old) => {
                        const set = new Set(old[m.id] ?? []);
                        if (set.has(d.id)) set.delete(d.id);
                        else set.add(d.id);
                        return { ...old, [m.id]: set };
                      })
                    }
                    className={cn(
                      "flex min-h-12 w-full items-center gap-3 rounded-lg border p-3 text-left text-sm",
                      on ? "border-primary bg-primary/5" : "border-border bg-background",
                    )}
                  >
                    {tickBox(on)}
                    {groupLabel(d)}
                  </button>
                );
              })}
            </fieldset>
          ))}
          <StepButtons busy={busy} onBack={() => go(2)} onNext={saveGroups} t={t} />
        </div>
      )}

      {step === 4 && (
        <div className="space-y-4">
          {(["MEMBERS", "STAFF"] as const).map((v) => (
            <label key={v} className="flex min-h-12 cursor-pointer items-start gap-3 rounded-lg border border-border bg-card p-3">
              <input type="radio" name="who" checked={who === v} onChange={() => setWho(v)} className="mt-1 h-5 w-5" />
              <span>
                <span className="block text-sm font-semibold">{tJoin(v === "MEMBERS" ? "whoMembers" : "whoStaff")}</span>
                <span className="block text-sm text-muted-foreground">
                  {tJoin(v === "MEMBERS" ? "whoMembersHint" : "whoStaffHint")}
                </span>
              </span>
            </label>
          ))}
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block space-y-1">
              <span className="text-sm font-semibold">{tJoin("opensLabel")}</span>
              <input type="datetime-local" value={opens} onChange={(e) => setOpens(e.target.value)} className={input} />
            </label>
            <label className="block space-y-1">
              <span className="text-sm font-semibold">{tJoin("closesLabel")}</span>
              <input type="datetime-local" value={closes} onChange={(e) => setCloses(e.target.value)} className={input} />
            </label>
          </div>
          {groupsCount > 0 && (
            <div className="space-y-2">
              <p className="text-sm font-semibold">{t("limits")}</p>
              {modules.flatMap((m) =>
                (m.categories ?? []).map((c) => (
                  <label key={c.id} className="flex min-h-12 items-center justify-between gap-3 rounded-lg border border-border bg-card px-3">
                    <span className="text-sm">
                      {pickField(locale, m, "name")} · {pickField(locale, c, "name")}
                    </span>
                    <input
                      type="number"
                      min={1}
                      inputMode="numeric"
                      placeholder={t("noLimit")}
                      value={limits[c.id] ?? ""}
                      onChange={(e) => setLimits((old) => ({ ...old, [c.id]: e.target.value }))}
                      className="min-h-11 w-28 rounded-lg border border-border bg-background px-2 text-base"
                    />
                  </label>
                )),
              )}
            </div>
          )}
          <StepButtons busy={busy} onBack={() => go(3)} onNext={saveEntries} t={t} />
        </div>
      )}

      {step === 5 && festival && (
        <div className="space-y-4">
          <dl className="space-y-2 rounded-xl border border-border bg-card p-4 text-sm">
            <Row label={t("name")} value={pickField(locale, festival, "title")} />
            <Row
              label={t("kind")}
              value={festival.event_type ? `${festival.event_type.icon} ${pickField(locale, festival.event_type, "name")}` : t("kindNone")}
            />
            <Row label={t("dates")} value={[festival.start_date, festival.end_date].filter(Boolean).join(" – ") || "—"} />
            <Row label={t("place")} value={pickField(locale, festival, "venue") || "—"} />
            <Row label={t("activitiesAndGroups")} value={t("counts", { activities: modules.length, groups: groupsCount })} />
            <Row label={tJoin("settingsTitle")} value={tJoin(festival.who_can_join === "STAFF" ? "whoStaff" : "whoMembers")} />
          </dl>
          {modules.some((m) => !(m.categories ?? []).length) && (
            <p className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
              {t("noGroupsWarn", {
                names: modules
                  .filter((m) => !(m.categories ?? []).length)
                  .map((m) => pickField(locale, m, "name"))
                  .join(", "),
              })}
            </p>
          )}
          <Link href={`/events/${festival.slug}`} className={cn(quiet, "w-full sm:w-auto")}>
            {t("preview")}
          </Link>
          {festival.is_published ? (
            <div className="space-y-3 rounded-xl border border-emerald-300 bg-emerald-50 p-4 dark:border-emerald-800 dark:bg-emerald-950/40">
              <p className="font-semibold text-emerald-900 dark:text-emerald-200">{note ?? t("isPublished")}</p>
              <ShareButton title={pickField(locale, festival, "title")} path={`/events/${festival.slug}`} />
              <Link href={`/work/events/${festival.slug}`} className={cn(primary, "w-full sm:w-auto")}>
                {t("openDashboard")}
              </Link>
            </div>
          ) : (
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={() => go(4)} className={quiet}>
                {t("back")}
              </button>
              <button type="button" disabled={busy} onClick={publish} className={primary}>
                {t("publish")}
              </button>
              <Link href="/work/events" className={quiet}>
                {t("finishLater")}
              </Link>
            </div>
          )}
        </div>
      )}

      {note && step !== 5 && (
        <p className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
          {note}
        </p>
      )}
      {error && <p className="text-sm font-medium text-rose-700 dark:text-rose-300">{error}</p>}
    </div>
  );
}

function StepButtons({
  busy,
  onBack,
  onNext,
  t,
}: {
  busy: boolean;
  onBack: () => void;
  onNext: () => void;
  t: ReturnType<typeof useTranslations>;
}) {
  return (
    <div className="grid grid-cols-2 gap-2 sm:flex">
      <button type="button" onClick={onBack} className={quiet}>
        {t("back")}
      </button>
      <button type="button" disabled={busy} onClick={onNext} className={primary}>
        {t("saveNext")}
      </button>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-wrap justify-between gap-2">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="font-semibold">{value}</dd>
    </div>
  );
}
