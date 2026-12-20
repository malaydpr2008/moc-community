"use client";

import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { fetchLibrary, updateCategory } from "@/lib/events/api";
import { divisionRule, type Division } from "@/lib/library";
import { pickField } from "@/lib/pick";

/** Spec 011 Part B: pick who fits a group from the library groups. */
export function GroupRulePicker({
  categoryId,
  divisionId,
  onSaved,
}: {
  categoryId: string;
  divisionId: string | null;
  onSaved: (message: string | null, error?: string | null) => void | Promise<void>;
}) {
  const t = useTranslations("join");
  const tLib = useTranslations("library");
  const locale = useLocale();
  const [divisions, setDivisions] = useState<Division[]>([]);
  const [value, setValue] = useState(divisionId ?? "");

  useEffect(() => {
    void fetchLibrary<Division>("divisions").then((res) => {
      if (res.ok && res.data) setDivisions(res.data);
    });
  }, []);

  useEffect(() => setValue(divisionId ?? ""), [divisionId, categoryId]);

  const label = (d: Division) => {
    const r = divisionRule(d);
    return `${pickField(locale, d, "name")} — ${tLib(`ageRule.${r.age}`, {
      min: r.min ?? 0,
      max: r.max ?? 0,
    })} · ${tLib(`genderOpt.${r.gender || "ANY"}`)}`;
  };

  const save = async (next: string) => {
    setValue(next);
    const res = await updateCategory(categoryId, { division_id: next || null });
    if (res.ok) await onSaved(t("ruleSaved"));
    else await onSaved(null, t("error.failed"));
  };

  return (
    <label className="block space-y-1 rounded-lg border border-border bg-background p-4">
      <span className="block text-sm font-semibold">{t("ruleLabel")}</span>
      <select
        value={value}
        onChange={(e) => void save(e.target.value)}
        className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
      >
        <option value="">{t("ruleNone")}</option>
        {divisions.map((d) => (
          <option key={d.id} value={d.id}>
            {label(d)}
          </option>
        ))}
      </select>
      <span className="block text-sm text-muted-foreground">{t("ruleHint")}</span>
    </label>
  );
}
