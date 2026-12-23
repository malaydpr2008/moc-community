"use client";

import * as React from "react";
import { Clock, HelpCircle, MapPin, MessageCircle, Navigation, Phone, Plus, Trash2, Utensils, Users } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { ActivityModule, EventInfo, EventNotice, InfoContact, InfoPlace, InfoQa } from "@moc-community/api-client";

import { BilingualField } from "@/components/domain/bilingual-field";
import { NoticesPanel } from "@/components/domain/live/notices";
import { PAGE_TITLE } from "@/components/domain/site/plain-list";
import { Input } from "@/components/ui/input";
import { fetchFestivalDetail, fetchFestivalInfo, fetchNotices, saveFestivalInfo } from "@/lib/events/api";
import { pick, pickField } from "@/lib/pick";
import { plainError } from "@/lib/connection";
import { LoadingBox } from "@/components/ui/loading-box";

function phoneDigits(raw: string): string {
  return raw.replace(/\D/g, "");
}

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
    <section>
      <h2 className="mb-2 flex items-center gap-2 font-heading text-[19px] font-bold">
        {icon}
        {title}
      </h2>
      {children}
    </section>
  );
}

function Text({ value }: { value: string }) {
  return <p className="whitespace-pre-line text-base leading-relaxed">{value}</p>;
}

/** Spec 019 US7: what people ask at the help desk; Organizers edit it here. */
export function InfoView({ slug }: { slug: string }) {
  const t = useTranslations("live.info");
  const tSections = useTranslations("site.sections");
  const tCoord = useTranslations("coordinators");
  const locale = useLocale();
  const [info, setInfo] = React.useState<FullInfo | null>(null);
  const [notices, setNotices] = React.useState<EventNotice[]>([]);
  const [modules, setModules] = React.useState<ActivityModule[]>([]);
  const [editing, setEditing] = React.useState(false);

  const load = React.useCallback(() => {
    void fetchFestivalInfo(slug).then((res) => res.ok && res.data && setInfo(withLists(res.data)));
    void fetchNotices(slug).then((res) => res.ok && res.data && setNotices(res.data.notices ?? []));
    void fetchFestivalDetail(slug)
      .then((res) => res.ok && res.data && setModules(res.data.modules ?? []))
      .catch(() => {});
  }, [slug]);
  React.useEffect(load, [load]);

  if (!info) return <LoadingBox className="h-40 rounded-xl border border-border bg-card" />;
  if (editing) {
    return (
      <InfoForm
        slug={slug}
        initial={toDraft(info)}
        modules={modules}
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
    <div className="space-y-8">
      <h1 className={PAGE_TITLE}>{tSections("info")}</h1>
      <NoticesPanel slug={slug} notices={notices} modules={modules} onChanged={load} />
      {info.can_edit && (
        <button
          type="button"
          onClick={() => setEditing(true)}
          className="inline-flex min-h-12 items-center rounded-lg bg-primary px-4 text-base font-semibold text-primary-foreground"
        >
          {empty ? t("add") : t("edit")}
        </button>
      )}
      {empty && (
        <p className="rounded-xl bg-secondary p-5">{t("empty")}</p>
      )}
      <div className="grid gap-8 lg:grid-cols-2">
        {(reach || info.map_link) && (
          <Card icon={<Navigation className="h-5 w-5 text-primary" />} title={t("howToReach")}>
            {reach && <Text value={reach} />}
            {info.map_link && (
              <a
                href={info.map_link}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-3 inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold hover:border-primary"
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
            <ul className="space-y-2 text-base">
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
            <ul className="divide-y divide-border text-base">
              {info.contacts.map((c, i) => {
                const digits = c.show_phone && c.phone ? phoneDigits(c.phone) : "";
                const village = pick(locale, c.village_unit ?? "", c.village_unit_hi ?? "");
                const modNames = (c.module_ids ?? [])
                  .map((mid) => modules.find((m) => m.id === mid))
                  .filter((m): m is ActivityModule => Boolean(m))
                  .map((m) => pickField(locale, m, "name"));
                return (
                  <li key={i} className="space-y-2 py-3">
                    <div className="space-y-0.5">
                      <p className="font-semibold text-foreground">
                        {pick(locale, c.name, c.name_hi ?? "")}
                        {pickField(locale, c, "role") ? (
                          <span className="font-normal text-muted-foreground">
                            {" "}
                            · {pickField(locale, c, "role")}
                          </span>
                        ) : null}
                      </p>
                      {village ? (
                        <p className="text-base text-muted-foreground">{village}</p>
                      ) : null}
                      {modNames.length > 0 ? (
                        <p className="text-base text-muted-foreground">
                          {modNames.join(" · ")}
                        </p>
                      ) : null}
                    </div>
                    {c.show_phone && c.phone ? (
                      <div className="flex flex-wrap gap-2">
                        <a
                          href={`tel:${c.phone}`}
                          className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold hover:border-primary"
                        >
                          <Phone className="h-4 w-4 shrink-0" aria-hidden="true" />
                          {tCoord("callButton")}
                        </a>
                        {digits.length >= 10 ? (
                          <a
                            href={`https://wa.me/${digits.length === 10 ? `91${digits}` : digits}`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold hover:border-primary"
                          >
                            <MessageCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
                            {tCoord("whatsappButton")}
                          </a>
                        ) : null}
                      </div>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          </Card>
        )}
      </div>
      {info.qa.length > 0 && (
        <Card icon={<HelpCircle className="h-5 w-5 text-primary" />} title={t("qa")}>
          <div className="divide-y divide-border">
            {info.qa.map((x, i) => (
              <details key={i} className="py-2">
                <summary className="min-h-12 cursor-pointer py-3 text-base font-semibold">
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
      <legend className="px-1 text-base font-bold">{title}</legend>
      {items.map((item, i) => (
        <div key={i} className="space-y-2 rounded-lg bg-secondary/40 p-3">
          {render(item, (patch) => onChange(items.map((x, j) => (j === i ? { ...x, ...patch } : x))), i)}
          <button
            type="button"
            onClick={() => onChange(items.filter((_, j) => j !== i))}
            className="inline-flex min-h-12 items-center gap-1.5 px-2 text-base font-semibold text-destructive"
          >
            <Trash2 className="h-4 w-4" />
            {t("removeRow")}
          </button>
        </div>
      ))}
      <button
        type="button"
        onClick={() => onChange([...items, blank])}
        className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border px-3 text-base font-semibold hover:border-primary"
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
  modules,
  onDone,
}: {
  slug: string;
  initial: Draft;
  modules: ActivityModule[];
  onDone: (saved: EventInfo | null) => void;
}) {
  const t = useTranslations("live.info");
  const tCoord = useTranslations("coordinators");
  const locale = useLocale();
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
    else setError(plainError(res) || t("saveFailed"));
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
      <label className="block space-y-1.5 text-base font-medium">
        {t("mapLink")}
        <Input type="url" value={d.map_link ?? ""} onChange={(e) => set({ map_link: e.target.value })} className="min-h-12 text-base" />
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
        blank={{
          name: "",
          name_hi: "",
          role: "",
          role_hi: "",
          village_unit: "",
          village_unit_hi: "",
          phone: "",
          show_phone: false,
          module_ids: [],
        }}
        onChange={(contacts) => set({ contacts })}
        render={(c, update, i) => {
          const selectedMods = new Set(c.module_ids ?? []);
          const toggleMod = (modId: string) => {
            const next = new Set(selectedMods);
            if (next.has(modId)) next.delete(modId);
            else next.add(modId);
            update({ module_ids: Array.from(next) });
          };
          return (
            <>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block space-y-1 text-base font-semibold text-muted-foreground">
                  {tCoord("nameEnLabel")}
                  <Input required maxLength={120} value={c.name} onChange={(e) => update({ name: e.target.value })} className="min-h-12 text-base" />
                </label>
                <label className="block space-y-1 text-base font-semibold text-muted-foreground">
                  {tCoord("nameHiLabel")}
                  <Input maxLength={120} value={c.name_hi ?? ""} onChange={(e) => update({ name_hi: e.target.value })} className="min-h-12 text-base" />
                </label>
              </div>
              <BilingualField id={`contact-role-${i}`} label={t("contactRole")} maxLength={120} en={c.role ?? ""} hi={c.role_hi ?? ""} onEn={(v) => update({ role: v })} onHi={(v) => update({ role_hi: v })} />
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block space-y-1 text-base font-semibold text-muted-foreground">
                  {tCoord("villageEnLabel")}
                  <Input
                    maxLength={120}
                    value={c.village_unit ?? ""}
                    onChange={(e) => update({ village_unit: e.target.value })}
                    className="min-h-12 text-base"
                  />
                </label>
                <label className="block space-y-1 text-base font-semibold text-muted-foreground">
                  {tCoord("villageHiLabel")}
                  <Input
                    maxLength={120}
                    value={c.village_unit_hi ?? ""}
                    onChange={(e) => update({ village_unit_hi: e.target.value })}
                    className="min-h-12 text-base"
                  />
                </label>
              </div>
              {modules.length > 0 ? (
                <div className="space-y-2">
                  <span className="block text-base font-semibold text-muted-foreground">
                    {tCoord("activitiesLabel")}
                  </span>
                  <div className="flex flex-wrap gap-2">
                    {modules.map((m) => (
                      <label
                        key={m.id}
                        className="inline-flex min-h-12 cursor-pointer items-center gap-2 rounded-lg border border-border bg-card px-3 text-base text-foreground"
                      >
                        <input
                          type="checkbox"
                          checked={selectedMods.has(m.id)}
                          onChange={() => toggleMod(m.id)}
                          className="h-5 w-5"
                        />
                        <span>{pickField(locale, m, "name")}</span>
                      </label>
                    ))}
                  </div>
                </div>
              ) : null}
              <label className="block space-y-1 text-base font-semibold text-muted-foreground">
                {t("contactPhone")}
                <Input type="tel" maxLength={20} value={c.phone ?? ""} onChange={(e) => update({ phone: e.target.value })} className="min-h-12 text-base" />
              </label>
              <label className="inline-flex min-h-12 items-center gap-2 text-base font-semibold">
                <input
                  type="checkbox"
                  checked={Boolean(c.show_phone)}
                  onChange={(e) => update({ show_phone: e.target.checked })}
                  className="h-5 w-5 accent-primary"
                />
                {tCoord("showPhoneLabel")}
              </label>
            </>
          );
        }}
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

      {error && <p role="alert" className="text-base font-semibold text-destructive">{error}</p>}
      <div className="flex gap-2">
        <button
          type="submit"
          disabled={busy}
          className="inline-flex min-h-12 items-center rounded-lg bg-primary px-5 text-base font-semibold text-primary-foreground disabled:opacity-50"
        >
          {t("save")}
        </button>
        <button type="button" onClick={() => onDone(null)} className="min-h-12 px-3 text-base font-semibold text-muted-foreground">
          {t("cancel")}
        </button>
      </div>
    </form>
  );
}
