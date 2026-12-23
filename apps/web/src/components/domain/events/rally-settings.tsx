"use client";

import { ChevronDown } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { updateModule } from "@/lib/events/api";
import { rulesFrom } from "@/lib/rally";

type Game = { id: string; template_type?: string; template_config?: unknown };

/** Spec 032 (FR-034, FR-037): how one of the event's games in sets is scored. */
export function RallySettings({ game, name, onSaved }: { game: Game; name: string; onSaved: () => void | Promise<void> }) {
  const t = useTranslations("rally.settings");
  const config = (game.template_config ?? {}) as Record<string, unknown>;
  const saved = JSON.stringify([game.id, rulesFrom(config), Boolean(config.rally_scoring)]);
  const [form, setForm] = useState({ on: false, bestOf: "", points: "", last: "", two: true });
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    const [, rules, on] = JSON.parse(saved) as [string, ReturnType<typeof rulesFrom>, boolean];
    setForm({
      on,
      bestOf: String(rules.best_of),
      points: String(rules.points),
      last: String(rules.last_points),
      two: rules.win_by_two,
    });
  }, [saved]);
  useEffect(() => setNote(null), [game.id]);

  if (game.template_type !== "SETS_POINTS") return null;

  const save = async () => {
    const whole = (raw: string, high: number) => /^\d+$/.test(raw.trim()) && Number(raw) >= 1 && Number(raw) <= high;
    if (!whole(form.bestOf, 9) || !whole(form.points, 200) || !whole(form.last, 200)) {
      setNote({ ok: false, text: t("badNumber") });
      return;
    }
    setBusy(true);
    setNote(null);
    const res = await updateModule(game.id, {
      template_config: {
        ...config,
        rally_scoring: form.on,
        best_of: Number(form.bestOf),
        points_to_win: Number(form.points),
        last_set_points: Number(form.last),
        win_by_two: form.two,
      },
    }).catch(() => null);
    setBusy(false);
    setNote(res?.ok ? { ok: true, text: t("saved") } : { ok: false, text: t("notSaved") });
    if (res?.ok) await onSaved();
  };

  const numbers = [
    ["bestOf", 9],
    ["points", 200],
    ["last", 200],
  ] as const;
  return (
    <details className="group rounded-xl border border-border p-4">
      <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between gap-2 text-base font-bold">
        {t("title", { name })}
        <ChevronDown className="h-5 w-5 shrink-0 transition-transform group-open:rotate-180" aria-hidden="true" />
      </summary>
      <div className="space-y-4 pt-3">
        <label className="flex min-h-12 items-center gap-3">
          <input type="checkbox" className="h-6 w-6 shrink-0" checked={form.on} onChange={(e) => setForm({ ...form, on: e.target.checked })} />
          <span>
            <span className="block text-base font-semibold">{t("on")}</span>
            <span className="block text-base text-muted-foreground">{t("onHelp")}</span>
          </span>
        </label>
        <div className="grid gap-3 sm:grid-cols-3">
          {numbers.map(([key, high]) => (
            <label key={key} className="space-y-1">
              <span className="block text-base font-semibold">{t(key)}</span>
              <Input
                type="number"
                inputMode="numeric"
                min={1}
                max={high}
                value={form[key]}
                onChange={(e) => setForm({ ...form, [key]: e.target.value })}
              />
            </label>
          ))}
        </div>
        <label className="flex min-h-12 items-center gap-3 text-base">
          <input type="checkbox" className="h-6 w-6 shrink-0" checked={form.two} onChange={(e) => setForm({ ...form, two: e.target.checked })} />
          {t("two")}
        </label>
        <p className="text-base text-muted-foreground">{t("started")}</p>
        <Button type="button" className="min-h-12 bg-foreground text-base font-bold text-background hover:bg-foreground hover:opacity-90" disabled={busy} onClick={() => void save()}>
          {t("save")}
        </Button>
        {note && (
          <p role={note.ok ? "status" : "alert"} className={note.ok ? "text-base font-semibold" : "text-base font-semibold text-destructive"}>
            {note.text}
          </p>
        )}
      </div>
    </details>
  );
}
