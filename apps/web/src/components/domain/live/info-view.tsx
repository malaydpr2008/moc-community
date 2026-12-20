"use client";

import * as React from "react";
import { Clock, HelpCircle, MapPin, Navigation, Phone, Plus, Trash2, Utensils, Users } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { EventInfo, EventNotice, InfoContact, InfoPlace, InfoQa } from "@moc-community/api-client";

import { BilingualField } from "@/components/domain/bilingual-field";
import { NoticesPanel } from "@/components/domain/live/notices";
import { Input } from "@/components/ui/input";
import { fetchFestivalInfo, fetchNotices, saveFestivalInfo } from "@/lib/events/api";
import { pick, pickField } from "@/lib/pick";

type Draft = Omit<EventInfo, "can_edit">;

const EMPTY: Draft = {
  how_to_reach: "",
  how_to_reach_hi: "",
  map_link: "",
  timings: "",
  timings_hi: "",
  facilities: "",
  facilities_hi: "",
  places: [],
  qa: [],
  contacts: [],
};

type FullInfo = EventInfo & { places: NonNullable<EventInfo["places"]>; qa: NonNullable<EventInfo["qa"]>; contacts: NonNullable<EventInfo["contacts"]> };

function withLists(info: EventInfo): FullInfo {
  return { ...info, places: info.places ?? [], qa: info.qa ?? [], contacts: info.contacts ?? [] };
}

function toDraft(info: EventInfo): Draft {
  const full = withLists(info);
  const draft = { ...EMPTY } as Record<string, unknown>;
  for (const key of Object.keys(EMPTY)) draft[key] = (full as Record<string, unknown>)[key] ?? draft[key];
  return draft as Draft;
}

function Card({ icon, title, children }: { icon: React.ReactNode; title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-xl border border-border bg-card p-5 shadow-xs">
      <h2 className="mb-3 flex items-center gap-2 font-heading text-base font-bold">
        {icon}
        {title}
      </h2>
      {children}
    </section>
  );
}

function Text({ value }: { value: string }) {
  return <p className="whitespace-pre-line text-sm leading-relaxed">{value}</p>;
}

/** Spec 019 US7: what people ask at the help desk; Organizers edit it here. */
export function InfoView({ slug }: { slug: string }) {
  const t = useTranslations("live.info");
  const locale = useLocale();
  const [info, setInfo] = React.useState<FullInfo | null>(null);
  const [notices, setNotices] = React.useState<EventNotice[]>([]);
  const [editing, setEditing] = React.useState(false);

  const load = React.useCallback(() => {
    void fetchFestivalInfo(slug).then((res) => res.ok && res.data && setInfo(withLists(res.data)));
    void fetchNotices(slug).then((res) => res.ok && res.data && setNotices(res.data.notices ?? []));
  }, [slug]);
  React.useEffect(load, [load]);

  if (!info) return <div className="h-40 animate-pulse rounded-xl border border-border bg-card" />;
  if (editing) {
    return (
      <InfoForm
        slug={slug}
        initial={toDraft(info)}
        onDone={(saved) => {
          if (saved) setInfo(withLists(saved));
          setEditing(false);
        }}
      />
    );
  }

  const reach = pick(locale, info.how_to_reach, info.how_to_reach_hi);
  const timings = pick(locale, info.timings, info.timings_hi);
  const facilities = pick(locale, info.facilities, info.facilities_hi);
  const empty = !reach && !info.map_link && !timings && !facilities && !info.places.length && !info.qa.length && !info.contacts.length && !notices.length;

  return (
    <div className="space-y-4">
      <NoticesPanel slug={slug} notices={notices} modules={[]} onChanged={load} />
      {info.can_edit && (
        <button
          type="button"
          onClick={() => setEditing(true)}
          className="inline-flex min-h-11 items-center rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground"
        >
          {empty ? t("add") : t("edit")}
        </button>
      )}
      {empty && (
        <p className="rounded-xl border border-dashed border-border bg-card p-8 text-center text-sm text-muted-foreground">
          {t("empty")}
        </p>
      )}
      <div className="grid gap-4 lg:grid-cols-2">
        {(reach || info.map_link) && (
          <Card icon={<Navigation className="h-5 w-5 text-primary" />} title={t("howToReach")}>
            {reach && <Text value={reach} />}
            {info.map_link && (
              <a
                href={info.map_link}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-3 inline-flex min-h-11 items-center gap-2 rounded-lg border border-border px-4 text-sm font-semibold hover:border-primary"
              >
                <MapPin className="h-4 w-4" />
                {t("openMap")}
              </a>
            )}
          </Card>
        )}
        {timings && (
          <Card icon={<Clock className="h-5 w-5 text-primary" />} title={t("timings")}>
            <Text value={timings} />
          </Card>
        )}
        {info.places.length > 0 && (
          <Card icon={<MapPin className="h-5 w-5 text-primary" />} title={t("places")}>
            <ul className="space-y-2 text-sm">
              {info.places.map((p, i) => (
                <li key={i}>
                  <span className="font-semibold">{pickField(locale, p, "name")}</span>
                  {pickField(locale, p, "where") && (
                    <span className="text-muted-foreground"> — {pickField(locale, p, "where")}</span>
                  )}
                </li>
              ))}
            </ul>
          </Card>
        )}
        {facilities && (
          <Card icon={<Utensils className="h-5 w-5 text-primary" />} title={t("facilities")}>
            <Text value={facilities} />
          </Card>
        )}
        {info.contacts.length > 0 && (
          <Card icon={<Users className="h-5 w-5 text-primary" />} title={t("contacts")}>
            <ul className="space-y-3 text-sm">
              {info.contacts.map((c, i) => (
                <li key={i} className="flex flex-wrap items-center justify-between gap-2">
                  <span>
                    <span className="font-semibold">{c.name}</span>
                    {pickField(locale, c, "role") && (
                      <span className="text-muted-foreground"> · {pickField(locale, c, "role")}</span>
                    )}
                  </span>
                  {c.phone && (
                    <a
                      href={`tel:${c.phone}`}
                      className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-border px-3 font-semibold hover:border-primary"
                    >
                      <Phone className="h-4 w-4" />
                      {t("call")}
                    </a>
                  )}
                </li>
              ))}
            </ul>
          </Card>
        )}
      </div>
      {info.qa.length > 0 && (
        <Card icon={<HelpCircle className="h-5 w-5 text-primary" />} title={t("qa")}>
          <div className="divide-y divide-border">
            {info.qa.map((x, i) => (
              <details key={i} className="py-2">
                <summary className="min-h-11 cursor-pointer py-2 text-sm font-semibold">
                  {pickField(locale, x, "q")}
                </summary>
                <Text value={pickField(locale, x, "a")} />
              </details>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}

function ListEditor<T>({
  title,
  items,
  blank,
  onChange,
  render,
}: {
  title: string;
  items: T[];
  blank: T;
  onChange: (items: T[]) => void;
  render: (item: T, update: (patch: Partial<T>) => void, index: number) => React.ReactNode;
}) {
  const t = useTranslations("live.info");
  return (
    <fieldset className="space-y-3 rounded-xl border border-border p-4">
      <legend className="px-1 text-sm font-bold">{title}</legend>
      {items.map((item, i) => (
        <div key={i} className="space-y-2 rounded-lg bg-secondary/40 p-3">
          {render(item, (patch) => onChange(items.map((x, j) => (j === i ? { ...x, ...patch } : x))), i)}
          <button
            type="button"
            onClick={() => onChange(items.filter((_, j) => j !== i))}
            className="inline-flex min-h-9 items-center gap-1 text-xs font-semibold text-destructive"
          >
            <Trash2 className="h-3.5 w-3.5" />
            {t("removeRow")}
          </button>
        </div>
      ))}
      <button
        type="button"
        onClick={() => onChange([...items, blank])}
        className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-border px-3 text-sm font-semibold hover:border-primary"
      >
        <Plus className="h-4 w-4" />
        {t("addRow")}
      </button>
    </fieldset>
  );
}

function InfoForm({
  slug,
  initial,
  onDone,
}: {
  slug: string;
  initial: Draft;
  onDone: (saved: EventInfo | null) => void;
}) {
  const t = useTranslations("live.info");
  const [d, setD] = React.useState<Draft>(initial);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const set = (patch: Partial<Draft>) => setD((prev) => ({ ...prev, ...patch }));

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    const res = await saveFestivalInfo(slug, d);
    setBusy(false);
    if (res.ok && res.data) onDone(res.data);
    else setError(res.error || t("saveFailed"));
  };

  const pair = (key: "how_to_reach" | "timings" | "facilities", label: string) => (
    <BilingualField
      id={`info-${key}`}
      label={label}
      multiline
      maxLength={3000}
      en={d[key] ?? ""}
      hi={d[`${key}_hi`] ?? ""}
      onEn={(v) => set({ [key]: v } as Partial<Draft>)}
      onHi={(v) => set({ [`${key}_hi`]: v } as Partial<Draft>)}
    />
  );

  return (
    <form onSubmit={save} className="space-y-5 rounded-xl border border-border bg-card p-5">
      {pair("how_to_reach", t("howToReach"))}
      <label className="block space-y-1.5 text-sm font-medium">
        {t("mapLink")}
        <Input type="url" value={d.map_link ?? ""} onChange={(e) => set({ map_link: e.target.value })} />
      </label>
      {pair("timings", t("timings"))}
      {pair("facilities", t("facilitiesHint"))}

      <ListEditor<InfoPlace>
        title={t("places")}
        items={d.places ?? []}
        blank={{ name: "", name_hi: "", where: "", where_hi: "" }}
        onChange={(places) => set({ places })}
        render={(p, update, i) => (
          <>
            <BilingualField id={`place-name-${i}`} label={t("placeName")} maxLength={64} en={p.name ?? ""} hi={p.name_hi ?? ""} onEn={(v) => update({ name: v })} onHi={(v) => update({ name_hi: v })} />
            <BilingualField id={`place-where-${i}`} label={t("placeWhere")} maxLength={300} en={p.where ?? ""} hi={p.where_hi ?? ""} onEn={(v) => update({ where: v })} onHi={(v) => update({ where_hi: v })} />
          </>
        )}
      />

      <ListEditor<InfoContact>
        title={t("contacts")}
        items={d.contacts ?? []}
        blank={{ name: "", role: "", role_hi: "", phone: "", show_phone: false }}
        onChange={(contacts) => set({ contacts })}
        render={(c, update, i) => (
          <>
            <label className="block space-y-1 text-xs font-semibold text-muted-foreground">
              {t("contactName")}
              <Input required maxLength={120} value={c.name} onChange={(e) => update({ name: e.target.value })} />
            </label>
            <BilingualField id={`contact-role-${i}`} label={t("contactRole")} maxLength={120} en={c.role ?? ""} hi={c.role_hi ?? ""} onEn={(v) => update({ role: v })} onHi={(v) => update({ role_hi: v })} />
            <label className="block space-y-1 text-xs font-semibold text-muted-foreground">
              {t("contactPhone")}
              <Input type="tel" maxLength={20} value={c.phone ?? ""} onChange={(e) => update({ phone: e.target.value })} />
            </label>
            <label className="inline-flex min-h-11 items-center gap-2 text-sm font-semibold">
              <input
                type="checkbox"
                checked={Boolean(c.show_phone)}
                onChange={(e) => update({ show_phone: e.target.checked })}
                className="h-5 w-5 accent-orange-600"
              />
              {t("consent")}
            </label>
          </>
        )}
      />

      <ListEditor<InfoQa>
        title={t("qa")}
        items={d.qa ?? []}
        blank={{ q: "", q_hi: "", a: "", a_hi: "" }}
        onChange={(qa) => set({ qa })}
        render={(x, update, i) => (
          <>
            <BilingualField id={`qa-q-${i}`} label={t("question")} maxLength={300} en={x.q ?? ""} hi={x.q_hi ?? ""} onEn={(v) => update({ q: v })} onHi={(v) => update({ q_hi: v })} />
            <BilingualField id={`qa-a-${i}`} label={t("answer")} multiline maxLength={2000} en={x.a ?? ""} hi={x.a_hi ?? ""} onEn={(v) => update({ a: v })} onHi={(v) => update({ a_hi: v })} />
          </>
        )}
      />

      {error && <p className="text-sm font-semibold text-destructive">{error}</p>}
      <div className="flex gap-2">
        <button
          type="submit"
          disabled={busy}
          className="inline-flex min-h-11 items-center rounded-lg bg-primary px-5 text-sm font-semibold text-primary-foreground disabled:opacity-50"
        >
          {t("save")}
        </button>
        <button type="button" onClick={() => onDone(null)} className="min-h-11 px-3 text-sm font-semibold text-muted-foreground">
          {t("cancel")}
        </button>
      </div>
    </form>
  );
}
