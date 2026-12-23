"use client";

import {
  apiFetch,
  type AdminMemberProfile,
  type CategoryDetail,
  type CategoryFormatEnum,
  type EventCategory,
  type FestivalDetail,
} from "@moc-community/api-client";
import { CalendarCog, ChevronDown, Medal, Newspaper, Settings, Trash2 } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Do, Go, Nothing, PageHead, PART, Pick, SOFT, Tabs } from "@/components/domain/event-desk/bits";
import { DrawEditor } from "@/components/domain/event-desk/draw-editor";
import { GameMatches } from "@/components/domain/event-desk/game-matches";
import { GameQuestions } from "@/components/domain/event-desk/game-questions";
import { JudgedWinners } from "@/components/domain/event-desk/judge-marks";
import { isStageGame, useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { CategoryCombiner } from "@/components/domain/events/category-combiner";
import { CategoryListPanel, type AlsoPlays } from "@/components/domain/events/category-list-panel";
import { FinalListsNote, useListsFrozen } from "@/components/domain/events/final-lists";
import { QuickPodiumPanel } from "@/components/domain/events/quick-podium-panel";
import { RallySettings } from "@/components/domain/events/rally-settings";
import { useReplyError } from "@/components/domain/events/use-reply-error";
import { useRouter } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import type { EntryPerson } from "@/lib/entries";
import { deskHref, gameHref, readDesk, type GamePart } from "@/lib/event-desk";
import { deleteModule, fetchCategoryDetail, updateCategory } from "@/lib/events/api";
import { fetchPeople } from "@/lib/events/people-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

type Game = FestivalDetail["modules"][number];
const FORMATS = ["KNOCKOUT", "ROUND_ROBIN", "GROUPS_KNOCKOUT", "DIRECT_PODIUM", "MANUAL"] as const;

/** Everybody who can be entered. Only staff may ask, so it is loaded where entries are made. */
function useMembers(wanted: boolean): EntryPerson[] {
  const [people, setPeople] = React.useState<EntryPerson[]>([]);
  React.useEffect(() => {
    if (!wanted) return;
    let here = true;
    void orOffline(apiFetch<AdminMemberProfile[]>("/api/v1/members/")).then((r) => {
      if (!here || !r.ok || !r.data) return;
      setPeople(
        r.data.map((m) => ({
          id: m.id,
          full_name: m.full_name,
          phone: m.phone ?? "",
          date_of_birth: m.date_of_birth ?? null,
          approx_age: m.approx_age ?? null,
          village_unit: m.village_unit ?? "",
          gender: m.gender ?? "",
          age_group: m.age_group ?? "",
        })),
      );
    });
    return () => {
      here = false;
    };
  }, [wanted]);
  return people;
}

/** What else each person plays at this event, and who may be entered twice. Never kept on the phone. */
function useAlsoPlays(slug: string, wanted: boolean, game: Game, again: unknown): ReadonlyMap<string, AlsoPlays> | undefined {
  const locale = useLocale();
  const [data, setData] = React.useState<ReadonlyMap<string, AlsoPlays>>();
  const { name, name_hi } = game;
  React.useEffect(() => {
    if (!wanted) return;
    let here = true;
    void orOffline(fetchPeople(slug)).then((res) => {
      if (!here || !res.ok || !res.data) return;
      const twice = new Set(res.data.pairs.flatMap((p) => [p.one.member_id, p.two.member_id]));
      setData(
        new Map(
          res.data.people.map((p) => {
            const others = [...p.games, ...p.cultural, ...p.fun].filter((g) => g.name !== name || g.name_hi !== name_hi);
            const also = [...new Set(others.map((g) => pickField(locale, g, "name")))].join(", ");
            return [p.member_id, { also, check: twice.has(p.member_id) ? "same" : p.over_limit ? "limit" : "" }];
          }),
        ),
      );
    });
    return () => {
      here = false;
    };
  }, [slug, wanted, name, name_hi, locale, again]);
  return data;
}

function GroupEntries({ game, group, onChanged }: { game: Game; group: EventCategory; onChanged: () => Promise<void> }) {
  const { slug, festival, may } = useEventDesk();
  const frozen = useListsFrozen(festival);
  const people = useMembers(!frozen);
  const also = useAlsoPlays(slug, may.review, game, group.registrations_count);
  if (!festival) return null;
  return (
    <div className="space-y-4">
      <FinalListsNote festival={festival} />
      <CategoryListPanel
        key={group.id}
        eventSlug={slug}
        festivalId={festival.id}
        category={group}
        people={people}
        eventStartDate={festival.start_date ?? null}
        frozen={frozen}
        also={also}
        importHref={may.review ? deskHref(slug, "entries", { part: "lists" }) : undefined}
        matchesHref={gameHref(slug, game.slug ?? "", "matches", group.id)}
        peopleHref={deskHref(slug, "entries", { part: "people" })}
        onChanged={onChanged}
      />
    </div>
  );
}

function GameSettings({ game, group }: { game: Game; group: EventCategory | undefined }) {
  const t = useTranslations("desk.game");
  const tFormat = useTranslations("directPodium");
  const tOld = useTranslations("eventManager");
  const locale = useLocale();
  const router = useRouter();
  const replyError = useReplyError();
  const { slug, reload, changed, say } = useEventDesk();
  const [busy, setBusy] = React.useState(false);
  const [asking, setAsking] = React.useState(false);
  const name = pickField(locale, game, "name");
  const { categories } = game;
  const low = (raw: string | undefined) => (raw ?? "").trim().toLowerCase();

  const setFormat = async (format: CategoryFormatEnum) => {
    if (!group) return;
    setBusy(true);
    const res = await orOffline(updateCategory(group.id, { format }));
    setBusy(false);
    if (res.ok) await changed(tFormat("formatUpdated"));
    else say(null, replyError(res, tFormat("formatUpdateError")));
  };
  const remove = async () => {
    setBusy(true);
    const res = await orOffline(deleteModule(game.id));
    setBusy(false);
    setAsking(false);
    if (!res.ok) return say(null, tOld(res.status === 409 ? "removeGameError" : "saveError"));
    router.replace(deskHref(slug, "games"));
    await reload();
  };

  return (
    <div className="space-y-6">
      {categories.length === 0 && <p className={cn(SOFT, "font-semibold")}>{t("groupsFirst")}</p>}
      <CategoryCombiner
        key={game.id}
        moduleId={game.id}
        gameName={name}
        existingSignatures={new Set(categories.map((c) => c.module_signature).filter((s): s is string => Boolean(s)))}
        existingBySignature={
          new Map(
            categories
              .filter((c) => c.module_signature)
              .map((c) => [
                String(c.module_signature),
                { id: c.id, name: c.name ?? "", name_hi: c.name_hi ?? "", registrations_count: c.registrations_count ?? 0 },
              ]),
          )
        }
        existingNames={new Set(categories.map((c) => low(c.name)).filter(Boolean))}
        existingNamesHi={new Set(categories.map((c) => low(c.name_hi)).filter(Boolean))}
        fallbackEntryType={game.entry_kind || "SOLO"}
        onCreated={reload}
      />
      {group && !isStageGame(game) && (
        <section className="space-y-2">
          <h2 className={PART}>{t("format", { group: pickField(locale, group, "name") })}</h2>
          <fieldset disabled={busy} className="sm:max-w-md">
            <Pick
              label={t("format", { group: pickField(locale, group, "name") })}
              value={group.format ?? "MANUAL"}
              onChange={(v) => void setFormat(v as CategoryFormatEnum)}
              options={FORMATS.map((f) => ({ value: f, text: tFormat(`formats.${f}`) }))}
            />
          </fieldset>
        </section>
      )}
      <RallySettings game={game} name={name} onSaved={reload} />
      <GameQuestions key={`${game.id}/${game.updated_at}`} mod={game} onSaved={reload} />
      <div className="flex flex-wrap gap-2.5">
        <Go href={`/work/events/${slug}/games#${game.slug}`} icon={CalendarCog}>
          {t("dates")}
        </Go>
        <Do icon={Trash2} aria-expanded={asking} onClick={() => setAsking((v) => !v)}>
          {t("remove")}
        </Do>
      </div>
      {asking && (
        <div role="alert" className={cn(SOFT, "space-y-3")}>
          <p className="font-semibold">{tOld("confirmRemoveGame", { name })}</p>
          <div className="flex flex-wrap gap-2.5">
            <Do disabled={busy} onClick={() => void remove()} className="border-destructive text-destructive">
              {t("removeYes")}
            </Do>
            <Do onClick={() => setAsking(false)}>{t("no")}</Do>
          </div>
        </div>
      )}
    </div>
  );
}

/** Everything about one game in one place: entries, draw, matches and winners of each of its groups. */
export function GamePage() {
  const t = useTranslations("desk.game");
  const tGames = useTranslations("desk.games");
  const locale = useLocale();
  const router = useRouter();
  const search = useSearchParams();
  const { slug, festival, groups, may, reload } = useEventDesk();
  const view = readDesk(search);
  const game = festival?.modules.find((m) => m.slug === view.game || m.id === view.game);
  const group = game?.categories.find((c) => c.id === view.group) ?? game?.categories[0];
  const groupId = group?.id;

  const [detail, setDetail] = React.useState<CategoryDetail | null>(null);
  const loadDetail = React.useCallback(async () => {
    if (!groupId) return;
    const res = await orOffline(fetchCategoryDetail(groupId));
    if (res.ok && res.data) setDetail(res.data);
  }, [groupId]);
  React.useEffect(() => {
    setDetail(null);
    void loadDetail();
  }, [loadDetail]);
  const refresh = React.useCallback(() => {
    void loadDetail();
    void reload();
  }, [loadDetail, reload]);

  if (!festival) return null;
  const back = { href: deskHref(slug, "games"), label: tGames("title") };
  if (!game) {
    return (
      <div className="space-y-4">
        <PageHead title={tGames("title")} back={back} />
        <Nothing>{t("gone")}</Nothing>
      </div>
    );
  }

  const stage = isStageGame(game);
  const podium = group?.format === "DIRECT_PODIUM";
  const name = pickField(locale, game, "name");
  const counted = (id: string) => groups.find((g) => g.id === id)?.entries ?? 0;
  const groupText = (c: EventCategory) => t("groupCount", { name: pickField(locale, c, "name"), count: counted(c.id) || (c.registrations_count ?? 0) });
  const matches = detail
    ? (detail.matches ?? []).filter((m) => !(m.score_payload as { bye?: unknown } | null)?.bye).length
    : (group?.matches_count ?? 0);
  const href = (part: GamePart, id = groupId) => gameHref(slug, game.slug ?? "", part, id);
  const parts: { key: GamePart; text: string }[] = [
    { key: "entries", text: t("tab.entries", { count: group ? counted(group.id) || (group.registrations_count ?? 0) : 0 }) },
    ...(stage || podium || !may.manage ? [] : [{ key: "draw" as const, text: t("tab.draw") }]),
    { key: "matches", text: stage ? t("tab.stage") : podium ? t("tab.places") : t("tab.matches", { count: matches }) },
    ...(may.results ? [{ key: "winners" as const, text: t("tab.winners") }] : []),
  ];
  const settings = view.part === "settings" || (!group && may.manage);
  const on = parts.some((p) => p.key === view.part) ? view.part : "entries";
  const total = game.categories.reduce((n, c) => n + (counted(c.id) || (c.registrations_count ?? 0)), 0);

  return (
    <div className="space-y-4">
      <PageHead title={name} sub={tGames("facts", { groups: game.categories.length, entries: total })} back={settings && group ? { href: href("entries"), label: name } : back}>
        {game.categories.length > 1 && group && (
          <Pick
            label={t("group")}
            value={group.id}
            onChange={(id) => router.push(href(settings ? "settings" : on, id))}
            className="sm:w-72"
            options={game.categories.map((c) => ({ value: c.id, text: groupText(c) }))}
          />
        )}
        {may.manage && !settings && (
          <Go href={href("settings")} icon={Settings}>
            {t("settings")}
          </Go>
        )}
      </PageHead>
      {settings ? (
        <GameSettings game={game} group={group} />
      ) : !group ? (
        <Nothing>{t("noGroups")}</Nothing>
      ) : (
        <>
          {game.categories.length === 1 && <p className="font-semibold">{pickField(locale, group, "name")}</p>}
          <Tabs label={name} on={on} tabs={parts.map((p) => ({ ...p, href: href(p.key) }))} />
          {on === "entries" && <GroupEntries game={game} group={group} onChanged={async () => refresh()} />}
          {on === "draw" && (
            <DrawEditor
              key={group.id}
              categoryId={group.id}
              slug={slug}
              entriesHref={href("entries")}
              matchesHref={href("matches")}
              onChanged={refresh}
            />
          )}
          {on === "matches" && <GameMatches key={group.id} game={game} group={group} detail={detail} onChanged={refresh} />}
          {on === "winners" && (
            <div className="space-y-4">
              <p className="text-muted-foreground">{t(stage && game.template_type === "JUDGE_RUBRIC" ? "winnersFromMarks" : stage || podium ? "winnersNote" : "winnersFromFinal")}</p>
              {stage && game.template_type === "JUDGE_RUBRIC" ? (
                <JudgedWinners key={group.id} categoryId={group.id} listName={`${name}, ${pickField(locale, group, "name")}`} onChanged={reload} />
              ) : (
                <QuickPodiumPanel key={group.id} plain categoryId={group.id} listName={`${name}, ${pickField(locale, group, "name")}`} onChanged={reload} />
              )}
              <div className="flex flex-wrap gap-2.5">
                <Go href={`/work/events/${slug}/awards`} icon={Medal}>
                  {t("awards")}
                </Go>
                <Go href={`/work/events/${slug}/news/new`} icon={Newspaper}>
                  {t("write")}
                </Go>
                <Go href={`/events/${slug}/winners`} icon={ChevronDown} className="[&_svg]:-rotate-90">
                  {t("publicWinners")}
                </Go>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
