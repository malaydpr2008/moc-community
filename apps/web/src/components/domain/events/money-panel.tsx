"use client";

import type { MoneyTotals } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { orOffline } from "@/lib/connection";
import { formatDate } from "@/lib/events/dates";
import { fetchMoney } from "@/lib/events/invoice-api";
import { rupees } from "@/lib/events/invoice-labels";
import { pickField } from "@/lib/pick";

/** Spec 032 (FR-033): expected, came in and still due, for the event, each game and each day. */
export function MoneyPanel({ slug, refreshKey }: { slug: string; refreshKey: number }) {
  const t = useTranslations("money");
  const locale = useLocale();
  const [data, setData] = useState<MoneyTotals | null>(null);

  useEffect(() => {
    let active = true;
    void orOffline(fetchMoney(slug)).then((r) => active && r.ok && setData(r.data));
    return () => {
      active = false;
    };
  }, [slug, refreshKey]);

  if (!data) return null;
  const { total } = data;
  const parts = [
    ["expected", total.expected],
    ["cash", total.cash],
    ["online", total.online],
    ...(total.other > 0 ? [["other", total.other] as const] : []),
    ["due", total.due],
  ] as const;

  return (
    <section className="space-y-3 rounded-2xl border border-border bg-card p-4">
      <h2 className="font-heading text-lg font-bold">{t("title")}</h2>
      <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {parts.map(([key, amount]) => (
          <div key={key} className="rounded-lg bg-muted/50 p-3">
            <dt className="text-base text-muted-foreground">{t(key)}</dt>
            <dd className="text-xl font-bold tabular-nums">{rupees(amount)}</dd>
          </div>
        ))}
      </dl>
      <details>
        <summary className="flex min-h-12 cursor-pointer items-center text-base font-semibold text-primary">
          {t("byGame")}
        </summary>
        <ul className="divide-y divide-border">
          {data.games.map((game) => (
            <li key={game.module_id} className="flex flex-wrap justify-between gap-x-4 py-2 text-base">
              <span className="font-semibold">{pickField(locale, game, "module_name")}</span>
              <span className="tabular-nums">
                {t("gameLine", {
                  paid: rupees(game.cash + game.online + game.other),
                  due: rupees(game.due),
                })}
              </span>
            </li>
          ))}
        </ul>
      </details>
      {data.days.length > 0 && (
        <details>
          <summary className="flex min-h-12 cursor-pointer items-center text-base font-semibold text-primary">
            {t("byDay")}
          </summary>
          <ul className="divide-y divide-border">
            {data.days.map((day) => (
              <li
                key={`${day.date}-${day.staff_name}`}
                className="flex flex-wrap justify-between gap-x-4 py-2 text-base"
              >
                <span>
                  {formatDate(locale, day.date)} · {day.staff_name}
                </span>
                <span className="font-semibold tabular-nums">{rupees(day.amount)}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
