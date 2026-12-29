"use client";

import * as React from "react";
import { ListOrdered, Printer, Search, SlidersHorizontal, UserPlus, Users, WifiOff, X } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";

import { useParticipantList } from "@/components/domain/event-site/use-participant-list";
import { ParticipantSheet } from "@/components/domain/events/participant-sheet";
import { EventPageShare } from "@/components/domain/site/invite";
import { PAGE_TITLE, PlainList, PlainRow } from "@/components/domain/site/plain-list";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Link } from "@/i18n/routing";
import { findPeople, gameNames, sortPeople, villagesOf, type SheetPerson } from "@/lib/events/participant-people";
import { pickField } from "@/lib/pick";
import { LoadingBox } from "@/components/ui/loading-box";

const PAGE = 60;
const SELECT =
  "min-h-13 w-full rounded-[10px] border border-input bg-background px-3 text-base focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

// Two of them share a row on a phone, so long words may take a second line.
const ACTION = "h-auto min-h-13 whitespace-normal rounded-[10px] px-3 text-center leading-snug lg:px-5 [&_svg]:size-5";

export function personPath(slug: string, person: Pick<SheetPerson, "number">): string | null {
  return person.number ? `/events/${slug}/people/${encodeURIComponent(person.number)}` : null;
}

function You() {
  const t = useTranslations("people038");
  return (
    <span className="ml-2 inline-block rounded-md bg-accent px-2 text-base font-semibold text-accent-foreground">
      {t("you")}
    </span>
  );
}

/** What people come here to do besides reading. It stands above the list and again below it. */
function ListActions({ slug, canDigitize, canEdit }: { slug: string; canDigitize: boolean; canEdit: boolean }) {
  const t = useTranslations("people038");
  return (
    <div className={canDigitize ? "grid grid-cols-2 gap-2 lg:flex lg:gap-3" : "grid lg:flex"}>
      {canDigitize && (
        <Button asChild className={ACTION}>
          <Link href={`/events/${slug}/digitize`}>
            <UserPlus aria-hidden="true" />
            {t("notOnList")}
          </Link>
        </Button>
      )}
      <Button asChild variant="outline" className={ACTION}>
        <Link href={`/events/${slug}/participants?view=games`}>
          <ListOrdered aria-hidden="true" />
          {canEdit ? t("byGameStaff") : t("byGame")}
        </Link>
      </Button>
    </div>
  );
}

/** Who takes part, by person (spec 038, story 3). The list game by game is one tap away. */
export function ParticipantsPage({ slug }: { slug: string }) {
  const query = useSearchParams();
  const t = useTranslations("people038");
  const byGame = query.get("view") === "games";
  if (byGame) {
    return (
      <div className="space-y-4">
        <h1 className={PAGE_TITLE}>{t("byGame")}</h1>
        <Button asChild variant="outline" className={ACTION}>
          <Link href={`/events/${slug}/participants`}>
            <Users aria-hidden="true" />
            {t("byPerson")}
          </Link>
        </Button>
        <ParticipantSheet festivalSlug={slug} initialSearch={query.get("q") ?? ""} />
      </div>
    );
  }
  return <PeopleList slug={slug} startWith={query.get("q") ?? ""} />;
}

function PeopleList({ slug, startWith }: { slug: string; startWith: string }) {
  const t = useTranslations("people038");
  const locale = useLocale();
  const { data, people, state, reload } = useParticipantList(slug);
  const [text, setText] = React.useState(startWith);
  const [moduleId, setModuleId] = React.useState("");
  const [village, setVillage] = React.useState("");
  const [filtersOpen, setFiltersOpen] = React.useState(false);
  const [shown, setShown] = React.useState(PAGE);

  const sorted = React.useMemo(() => sortPeople(people, locale), [people, locale]);
  const found = React.useMemo(
    () => findPeople(sorted, { text, moduleId, village }),
    [sorted, text, moduleId, village],
  );
  const villages = React.useMemo(() => villagesOf(people, locale), [people, locale]);
  const activeFilters = Number(Boolean(moduleId)) + Number(Boolean(village));
  React.useEffect(() => setShown(PAGE), [text, moduleId, village]);

  if (!data) {
    return (
      <div className="space-y-4">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        {state === "error" ? (
          <div className="space-y-3 rounded-xl bg-secondary p-5">
            <p>{t("loadError")}</p>
            <Button type="button" variant="outline" onClick={reload}>
              {t("tryAgain")}
            </Button>
          </div>
        ) : (
          <LoadingBox className="h-96 rounded-xl bg-secondary" />
        )}
      </div>
    );
  }

  const visible = found.slice(0, shown);
  const actions = (
    <ListActions slug={slug} canDigitize={data.festival.public_intake_open} canEdit={data.can_direct_edit} />
  );

  return (
    <div className="space-y-4 lg:space-y-5">
      <div className="flex items-baseline justify-between gap-3">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        <p role="status" className="shrink-0 text-muted-foreground lg:text-lg">
          {t("count", { count: found.length })}
        </p>
      </div>

      {state === "offline" && (
        <p role="status" className="flex items-start gap-3 rounded-xl bg-secondary px-4 py-3 font-medium">
          <WifiOff className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          {t("offline")}
        </p>
      )}

      <div className="flex gap-2 lg:gap-3">
        <div className="flex min-h-13 min-w-0 flex-1 items-center rounded-[10px] border border-input bg-background focus-within:ring-2 focus-within:ring-ring">
          <Search className="ml-3 h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
          <input
            type="search"
            value={text}
            onChange={(e) => setText(e.target.value)}
            aria-label={t("search")}
            placeholder={t("searchShort")}
            className="min-h-12 min-w-0 flex-1 bg-transparent px-2.5 text-[17px] outline-none placeholder:text-muted-foreground [&::-webkit-search-cancel-button]:hidden"
          />
          {text && (
            <button
              type="button"
              onClick={() => setText("")}
              aria-label={t("clearSearch")}
              className="inline-flex h-12 w-12 shrink-0 items-center justify-center"
            >
              <X className="h-5 w-5" aria-hidden="true" />
            </button>
          )}
        </div>
        <button
          type="button"
          aria-expanded={filtersOpen}
          aria-controls="people-filters"
          onClick={() => setFiltersOpen((v) => !v)}
          className="inline-flex min-h-13 shrink-0 items-center gap-2 rounded-[10px] border border-input px-4 text-base font-semibold hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <SlidersHorizontal className="h-5 w-5" aria-hidden="true" />
          {t("filters")}
          {activeFilters > 0 && (
            <span className="inline-flex h-6 min-w-6 items-center justify-center rounded-full bg-primary px-1.5 text-base font-bold text-primary-foreground">
              {activeFilters}
              <span className="sr-only">{t("filtersOn")}</span>
            </span>
          )}
        </button>
        <Link
          href={`/events/${slug}/participants/print`}
          className="hidden min-h-13 shrink-0 items-center gap-2 rounded-[10px] border border-input px-4 text-base font-semibold hover:bg-secondary lg:inline-flex"
        >
          <Printer className="h-5 w-5" aria-hidden="true" />
          {t("print")}
        </Link>
      </div>

      {filtersOpen && (
        <div id="people-filters" className="grid gap-4 rounded-xl bg-secondary p-4 sm:grid-cols-2">
          <div className="space-y-1.5">
            <Label htmlFor="people-game" className="text-base">
              {t("game")}
            </Label>
            <select id="people-game" value={moduleId} onChange={(e) => setModuleId(e.target.value)} className={SELECT}>
              <option value="">{t("allGames")}</option>
              {data.filters.activities.map((a) => (
                <option key={a.id} value={a.id}>
                  {pickField(locale, a, "name")}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="people-village" className="text-base">
              {t("village")}
            </Label>
            <select id="people-village" value={village} onChange={(e) => setVillage(e.target.value)} className={SELECT}>
              <option value="">{t("allVillages")}</option>
              {villages.map((v) => (
                <option key={v.value} value={v.value}>
                  {v.label}
                </option>
              ))}
            </select>
          </div>
          {activeFilters > 0 && (
            <Button
              type="button"
              variant="outline"
              className="sm:col-span-2 sm:justify-self-start"
              onClick={() => {
                setModuleId("");
                setVillage("");
              }}
            >
              {t("clearFilters")}
            </Button>
          )}
        </div>
      )}

      {actions}

      {found.length === 0 ? (
        <div className="space-y-2 rounded-xl bg-secondary p-5">
          <p className="text-lg font-semibold">{people.length ? t("notFound") : t("nobodyYet")}</p>
          {people.length > 0 && <p>{t("notFoundHint")}</p>}
        </div>
      ) : (
        <>
          <PlainList className="lg:hidden">
            {visible.map((p) => {
              const href = personPath(slug, p);
              const lines = (
                <>
                  <span className="block">{pickField(locale, p, "village")}</span>
                  <span className="block">{gameNames(p, locale).join(", ")}</span>
                </>
              );
              const name = (
                <>
                  {pickField(locale, p, "name")}
                  {p.isMe && <You />}
                </>
              );
              return href ? (
                <PlainRow key={p.key} href={href} title={name}>
                  {lines}
                </PlainRow>
              ) : (
                <li key={p.key} className="py-2">
                  <span className="block text-[17px] font-semibold leading-6">{name}</span>
                  <span className="block text-muted-foreground">{lines}</span>
                </li>
              );
            })}
          </PlainList>

          <table className="hidden w-full text-left text-[17px] lg:table">
            <thead className="border-b border-input text-base text-muted-foreground">
              <tr>
                {(["name", "village", "playsIn", "number"] as const).map((key) => (
                  <th key={key} scope="col" className="px-4 py-3 font-semibold first:pl-0">
                    {t(key)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {visible.map((p) => {
                const href = personPath(slug, p);
                const name = pickField(locale, p, "name");
                return (
                  <tr key={p.key} className="hover:bg-secondary/60">
                    <th scope="row" className="px-4 py-0.5 pl-0 font-bold">
                      {href ? (
                        <Link href={href} className="inline-flex min-h-12 items-center hover:text-primary">
                          {name}
                        </Link>
                      ) : (
                        name
                      )}
                      {p.isMe && <You />}
                    </th>
                    <td className="px-4 py-0.5">{pickField(locale, p, "village")}</td>
                    <td className="px-4 py-0.5">{gameNames(p, locale).join(", ")}</td>
                    <td className="whitespace-nowrap px-4 py-0.5 tabular-nums">{p.number}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>

          {found.length > shown && (
            <Button type="button" variant="outline" className="w-full" onClick={() => setShown((n) => n + PAGE)}>
              {t("showMore", { count: Math.min(PAGE, found.length - shown) })}
            </Button>
          )}
        </>
      )}

      <nav aria-label={t("more")} className="space-y-2 border-t border-border pt-4 lg:pt-5">
        {found.length > 0 && actions}
        <Button asChild variant="outline" className={`${ACTION} w-full lg:hidden`}>
          <Link href={`/events/${slug}/participants/print`}>
            <Printer aria-hidden="true" />
            {t("print")}
          </Link>
        </Button>
      </nav>
      <EventPageShare page="participants" title={t("title")} />
    </div>
  );
}
