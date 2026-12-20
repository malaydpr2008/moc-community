"use client";

import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { fetchLibrary, updateFestival } from "@/lib/events/api";
import type { EventTypeItem } from "@/lib/library";
import { pickField } from "@/lib/pick";

/** Spec 011 Part C: the kind of event (from the library), shown on the events list. */
export function EventTypePicker({
  slug,
  current,
  onSaved,
}: {
  slug: string;
  current: string | null;
  onSaved: (message: string | null, error?: string | null) => void | Promise<void>;
}) {
  const t = useTranslations("winnersPage");
  const locale = useLocale();
  const [types, setTypes] = useState<EventTypeItem[]>([]);
  const [value, setValue] = useState("");

  useEffect(() => {
    void fetchLibrary<EventTypeItem>("event-types").then((res) => {
      if (res.ok && res.data) setTypes(res.data);
    });
  }, []);

  useEffect(() => {
    setValue(types.find((x) => x.slug === current)?.id ?? "");
  }, [types, current, slug]);

  const save = async (next: string) => {
    setValue(next);
    const res = await updateFestival(slug, { event_type_id: next || null });
    if (res.ok) await onSaved(t("typeSaved"));
    else await onSaved(null, t("typeFailed"));
  };

  return (
    <label className="block space-y-1 rounded-lg border border-border p-4">
      <span className="block text-sm font-semibold">{t("typeLabel")}</span>
      <select
        value={value}
        onChange={(e) => void save(e.target.value)}
        className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
      >
        <option value="">{t("typeNone")}</option>
        {types.map((x) => (
          <option key={x.id} value={x.id}>
            {x.icon ? `${x.icon} ` : ""}
            {pickField(locale, x, "name")}
          </option>
        ))}
      </select>
    </label>
  );
}
