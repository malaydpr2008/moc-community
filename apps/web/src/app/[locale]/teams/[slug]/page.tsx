import type { PublicTeam } from "@moc-community/api-client";
import { Medal, Trophy } from "lucide-react";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { ShareButton } from "@/components/domain/ShareButton";
import { Face } from "@/components/domain/teams/person-picker";
import { TeamBadge } from "@/components/domain/teams/team-bits";
import { Link } from "@/i18n/routing";
import { pickField } from "@/lib/pick";
import { buildPageMetadata } from "@/lib/seo/metadata";
import { fetchPublicJson } from "@/lib/site/server";
import { roleLabel, squadOrder } from "@/lib/teams";
import { cn } from "@/lib/utils";

type Params = Promise<{ locale: string; slug: string }>;

const load = (slug: string) => fetchPublicJson<PublicTeam>(`/api/v1/teams/public/${encodeURIComponent(slug)}/`, 30);

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { locale, slug } = await params;
  const team = await load(slug);
  const path = `/teams/${slug}`;
  if (!team) return buildPageMetadata({ locale, path, title: locale === "hi" ? "टीम" : "Team" });
  const name = pickField(locale, team, "name");
  const game = pickField(locale, { name: team.game_name, name_hi: team.game_name_hi }, "name");
  return buildPageMetadata({ locale, path, title: `${name} · ${game}`, description: name });
}

/** Spec 017 Part D: a team's public page; names, photos and team roles only. */
export default async function TeamRoute({ params }: { params: Params }) {
  const { locale, slug } = await params;
  setRequestLocale(locale);
  const team = await load(slug);
  if (!team) notFound();
  const t = await getTranslations("teams.page");
  const name = pickField(locale, team, "name");
  const game = pickField(locale, { name: team.game_name, name_hi: team.game_name_hi }, "name");
  const players = squadOrder(team.players, team.roles);
  const medals = [
    { key: "gold", n: team.medals.gold, cls: "bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200" },
    { key: "silver", n: team.medals.silver, cls: "bg-slate-200 text-slate-900 dark:bg-slate-800 dark:text-slate-100" },
    { key: "bronze", n: team.medals.bronze, cls: "bg-orange-100 text-orange-900 dark:bg-orange-950/60 dark:text-orange-200" },
  ] as const;

  return (
    <div className="mx-auto max-w-3xl space-y-5 pb-8">
      <header className="flex flex-wrap items-center gap-4">
        <TeamBadge name={team.name} colour={team.colour} logo={team.logo_url} size="lg" />
        <div className="min-w-0 flex-1 basis-48">
          <h1 className="font-heading text-3xl font-extrabold">{name}</h1>
          <p className="text-base text-muted-foreground">
            {[game, team.area].filter(Boolean).join(" · ")}
          </p>
          <p className="text-base text-muted-foreground">
            {team.manager_name ? t("manager", { name: team.manager_name }) : t("noManager")}
          </p>
        </div>
        <div className="w-full sm:w-auto">
          <ShareButton title={`${name} · ${game}`} text={t("shareText", { name })} path={`/teams/${slug}`} />
        </div>
      </header>

      {medals.some((m) => m.n > 0) && (
        <div className="flex flex-wrap gap-2">
          {medals
            .filter((m) => m.n > 0)
            .map((m) => (
              <span key={m.key} className={cn("inline-flex min-h-10 items-center gap-1.5 rounded-full px-4 text-base font-bold", m.cls)}>
                <Medal className="h-4 w-4" />
                {t(m.key, { count: m.n })}
              </span>
            ))}
        </div>
      )}

      <section className="space-y-3">
        <h2 className="text-xl font-bold">{t("squad", { count: players.length })}</h2>
        {players.length === 0 ? (
          <p className="text-base text-muted-foreground">{t("noPlayers")}</p>
        ) : (
          <ul className="grid gap-2 sm:grid-cols-2">
            {players.map((p, i) => (
              <li key={`${p.full_name}-${i}`} className="flex min-h-16 items-center gap-3 rounded-xl border border-border bg-card p-3">
                <Face name={p.full_name} url={p.avatar_url} />
                <div className="min-w-0">
                  <p className="truncate text-base font-semibold">{p.full_name}</p>
                  {p.roles.length > 0 && (
                    <p className="truncate text-sm text-primary">
                      {p.roles.map((c) => roleLabel(team.roles, c, locale)).join(" · ")}
                    </p>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="space-y-3">
        <h2 className="text-xl font-bold">{t("events")}</h2>
        {team.events.length === 0 && <p className="text-base text-muted-foreground">{t("noEvents")}</p>}
        <ul className="space-y-2">
          {team.events.map((e) => (
            <li key={e.category_id} className="space-y-1.5 rounded-xl border border-border bg-card p-4">
              <div className="flex flex-wrap items-center gap-2">
                <Link href={`/events/${e.festival_slug}`} className="flex-1 text-base font-bold hover:underline">
                  {pickField(locale, { title: e.festival_title, title_hi: e.festival_title_hi }, "title")}
                </Link>
                {e.place && e.place <= 3 && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-3 py-1 text-sm font-bold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                    <Trophy className="h-4 w-4" />
                    {t(`place${e.place}`)}
                  </span>
                )}
              </div>
              <p className="text-sm text-muted-foreground">
                {pickField(locale, { name: e.module_name, name_hi: e.module_name_hi }, "name")} ·{" "}
                {pickField(locale, { name: e.category_name, name_hi: e.category_name_hi }, "name")}
              </p>
              {e.played > 0 && (
                <p className="text-base">{t("record", { played: e.played, won: e.won, lost: e.lost })}</p>
              )}
              <div className="flex flex-wrap gap-3 pt-1">
                <Link
                  href={`/events/${e.festival_slug}/bracket/${e.category_id}`}
                  className="inline-flex min-h-11 items-center text-sm font-semibold text-primary hover:underline"
                >
                  {t("bracket")}
                </Link>
              </div>
              {e.players.length > 0 && (
                <details className="text-sm">
                  <summary className="min-h-11 cursor-pointer py-2 font-semibold">{t("eventSquad", { count: e.players.length })}</summary>
                  <p className="text-muted-foreground">{e.players.join(", ")}</p>
                </details>
              )}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
