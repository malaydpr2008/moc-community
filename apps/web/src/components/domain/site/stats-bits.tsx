"use client";

import { Plus } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { GameRanking } from "@moc-community/api-client";

import { Link, useRouter } from "@/i18n/routing";
import { useAuth } from "@/components/domain/auth-provider";
import { pickField } from "@/lib/pick";

/** "Log a friendly game" for members; visitors are asked to sign in first (spec 015 US6). */
export function LogGameButton() {
  const t = useTranslations("site.stats");
  const { session } = useAuth();
  return (
    <Link
      href={session.authenticated ? "/stats/log" : "/auth/login?next=/stats/log"}
      className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground shadow-xs hover:opacity-95"
    >
      <Plus className="h-4 w-4" />
      {t("logGame")}
    </Link>
  );
}

export function YearPicker({ years, year, basePath }: { years: number[]; year: number; basePath: string }) {
  const t = useTranslations("site.stats");
  const router = useRouter();
  if (years.length < 2) return null;
  return (
    <label className="inline-flex items-center gap-2 text-sm font-semibold">
      {t("year")}
      <select
        value={year}
        onChange={(e) => router.push(`${basePath}?year=${e.target.value}`)}
        className="h-11 rounded-lg border border-border bg-card px-3 text-sm"
      >
        {years.map((y) => (
          <option key={y} value={y}>
            {y}
          </option>
        ))}
      </select>
    </label>
  );
}

export function RankingTable({ game, limit }: { game: GameRanking; limit?: number }) {
  const t = useTranslations("site.stats");
  const locale = useLocale();
  const rows = limit ? game.rows.slice(0, limit) : game.rows;
  return (
    <div className="overflow-x-auto rounded-xl border border-border bg-card shadow-xs">
      <table className="w-full text-sm">
        <caption className="sr-only">{pickField(locale, game, "module_name")}</caption>
        <thead className="bg-secondary/60 text-xs uppercase tracking-wide text-muted-foreground">
          <tr>
            <th scope="col" className="px-3 py-2 text-left">#</th>
            <th scope="col" className="px-3 py-2 text-left">{t("player")}</th>
            <th scope="col" className="px-3 py-2 text-right">{t("played")}</th>
            <th scope="col" className="px-3 py-2 text-right">{t("won")}</th>
            <th scope="col" className="px-3 py-2 text-right">{t("points")}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.registration_id} className="border-t border-border">
              <td className="px-3 py-2 font-mono text-xs text-muted-foreground">{r.position}</td>
              <td className="px-3 py-2 font-medium">{r.display_name}</td>
              <td className="px-3 py-2 text-right tabular-nums">{r.played}</td>
              <td className="px-3 py-2 text-right tabular-nums">{r.won}</td>
              <td className="px-3 py-2 text-right font-bold tabular-nums">{r.points}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
