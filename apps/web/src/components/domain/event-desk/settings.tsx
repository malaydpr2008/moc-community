"use client";

import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Do, Go, Mark, OpenRow, PageHead, PART, PlainLine, Rows } from "@/components/domain/event-desk/bits";
import { EventDetails } from "@/components/domain/event-desk/event-details";
import { NominationSettings } from "@/components/domain/event-desk/nomination-settings";
import { OrganizerName } from "@/components/domain/event-desk/organizer-name";
import { useEventDesk } from "@/components/domain/event-desk/use-event-desk";
import { EntrySettings } from "@/components/domain/events/entry-settings";
import { EventLifecycleBar } from "@/components/domain/events/event-lifecycle-bar";
import { useRouter } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { deskHref, readDesk } from "@/lib/event-desk";
import { makeFestivalCurrent, updateFestival } from "@/lib/events/api";
import { formatDateRange } from "@/lib/events/dates";
import { hideEmptyGroups } from "@/lib/events/people-api";
import { pick, pickField } from "@/lib/pick";

/** A change that visitors notice asks once before it is made. */
function Asked({ text, yes, no, busy, onYes, onNo }: { text: string; yes: string; no: string; busy: boolean; onYes: () => void; onNo: () => void }) {
  return (
    <li className="space-y-2.5 rounded-xl bg-secondary p-3.5">
      <p role="alert" className="font-semibold">
        {text}
      </p>
      <div className="flex flex-wrap gap-2">
        <Do look="dark" disabled={busy} onClick={onYes}>
          {yes}
        </Do>
        <Do disabled={busy} onClick={onNo}>
          {no}
        </Do>
      </div>
    </li>
  );
}

const LINES = ["name", "place", "text", "limits", "honours", "organizer"] as const;
type Line = (typeof LINES)[number];

/** Instead of one very long form: one line for each thing, and each line saves alone. */
export function SettingsPage() {
  const t = useTranslations("desk.settings");
  const tDesk = useTranslations("desk");
  const tSite = useTranslations("siteControls");
  const tManager = useTranslations("eventManager");
  const tGames = useTranslations("gamesSetup");
  const locale = useLocale();
  const router = useRouter();
  const search = useSearchParams();
  const { slug, festival, may, changed, waiting, unpaired, reload } = useEventDesk();
  const open = readDesk(search).open;
  const [asked, setAsked] = React.useState<"" | "show" | "hide" | "groups">("");
  const [busy, setBusy] = React.useState(false);

  if (!festival) return null;
  if (!may.manage) return <PageHead title={t("title")} sub={tDesk("notYours")} />;

  const toggle = (line: string) =>
    router.replace(deskHref(slug, "settings", { open: open === line ? "" : line }), { scroll: false });

  const limits = [
    festival.max_sports_per_person && t("limit.games", { count: festival.max_sports_per_person }),
    festival.max_cultural_per_person && t("limit.cultural", { count: festival.max_cultural_per_person }),
    festival.max_total_per_person && t("limit.total", { count: festival.max_total_per_person }),
  ].filter(Boolean);
  const subs: Record<Line, string> = {
    name: [pickField(locale, festival, "title"), formatDateRange(locale, festival.start_date, festival.end_date)].filter(Boolean).join(", "),
    place: pickField(locale, festival, "venue") || t("empty"),
    text: t("textSub"),
    limits: limits.join(", ") || t("noLimit"),
    honours: t(festival.nominations_open ? "honoursOpen" : "honoursClosed"),
    organizer: pick(locale, festival.organizer_name, festival.organizer_name_hi) || t("organizerEmpty"),
  };
  const body: Record<Line, () => React.ReactNode> = {
    name: () => <EventDetails festival={festival} part="name" onChanged={changed} />,
    place: () => (
      <div className="space-y-4">
        <EventDetails festival={festival} part="place" onChanged={changed} />
        <Go href={`/events/${slug}/info`}>{t("contact")}</Go>
      </div>
    ),
    text: () => <EventDetails festival={festival} part="text" onChanged={changed} />,
    limits: () => <EntrySettings festival={festival} onChanged={changed} />,
    honours: () => <NominationSettings festival={festival} slug={slug} onSaved={reload} />,
    organizer: () => <OrganizerName festival={festival} slug={slug} onSaved={reload} />,
  };

  const setCurrent = async (current: boolean) => {
    setBusy(true);
    const res = await orOffline(makeFestivalCurrent(slug, current));
    setBusy(false);
    await changed(res.ok ? tSite(current ? "currentSet" : "currentRemoved") : null, res.ok ? null : res.error === "offline" ? tDesk("offline") : res.error || tDesk("failed"));
  };
  const setShown = async (shown: boolean) => {
    setAsked("");
    setBusy(true);
    const res = await orOffline(
      updateFestival(slug, {
        is_published: shown,
        status: shown ? "OPEN_FOR_REGISTRATION" : "DRAFT",
        public_intake_open: shown,
        setup_step: 0,
      }),
    );
    setBusy(false);
    if (res.ok) return void (await changed(tManager(shown ? "publishedNote" : "unpublishedNote")));
    const code = "errorBody" in res ? res.errorBody?.code : "";
    await changed(null, code === "not_ready_to_open" ? tDesk("notReady") : res.status === 0 ? tDesk("offline") : tDesk("failed"));
  };
  const hideGroups = async () => {
    setAsked("");
    setBusy(true);
    const res = await orOffline(hideEmptyGroups(slug));
    setBusy(false);
    if (!res.ok || !res.data) return void (await changed(null, tGames("hideFailed")));
    const left = res.data.games_left_open;
    await changed(left.length ? tGames("hiddenSome", { count: res.data.hidden, games: left.join(", ") }) : tGames("hidden", { count: res.data.hidden }));
  };

  const empty = festival.modules.flatMap((m) => m.categories).filter((c) => c.registration_open && !c.registrations_count).length;
  const no = t("no");
  const heading = "scroll-mt-20";

  return (
    <div className="space-y-7">
      <PageHead title={t("title")} sub={t("sub")} />
      <section className="space-y-3">
        <h2 className={PART}>{t("stage")}</h2>
        <EventLifecycleBar
          festival={festival}
          waitingCount={waiting.entries}
          unpairedCount={unpaired}
          onChanged={changed}
          onReview={() => router.push(deskHref(slug, "entries"))}
        />
      </section>
      <div className="grid gap-x-10 gap-y-7 lg:grid-cols-[minmax(0,1.42fr)_minmax(0,1fr)]">
        <section className="min-w-0">
          <h2 className={PART}>{t("once")}</h2>
          <ul className="divide-y divide-border">
            {LINES.map((line) => {
              const on = open === line;
              return (
                <li key={line} id={`set-${line}`} className={heading}>
                  <div className="flex min-h-[70px] items-center gap-3 py-2">
                    <span className="min-w-0 flex-1">
                      <strong className="block break-words text-[17px] leading-6">{t(`line.${line}`)}</strong>
                      <span className="line-clamp-2 break-words text-muted-foreground">{subs[line]}</span>
                    </span>
                    <Do
                      aria-expanded={on}
                      aria-label={`${on ? tDesk("close") : tDesk("change")}: ${t(`line.${line}`)}`}
                      onClick={() => toggle(line)}
                    >
                      {on ? tDesk("close") : tDesk("change")}
                    </Do>
                  </div>
                  {on && <div className="pb-5 pt-1">{body[line]()}</div>}
                </li>
              );
            })}
          </ul>
        </section>
        <div className="min-w-0 space-y-7">
          <section>
            <h2 className={PART}>{t("visitors")}</h2>
            <Rows>
              <PlainLine
                title={t("main")}
                end={
                  <>
                    <Mark mood={festival.is_current ? "ok" : "calm"}>{festival.is_current ? t("yes") : no}</Mark>
                    <Do disabled={busy || (!festival.is_published && !festival.is_current)} onClick={() => void setCurrent(!festival.is_current)}>
                      {festival.is_current ? t("mainOff") : t("mainOn")}
                    </Do>
                  </>
                }
              >
                {t("mainSub")}
              </PlainLine>
              <PlainLine
                title={t("seen")}
                end={
                  <>
                    <Mark mood={festival.is_published ? "ok" : "warn"}>{festival.is_published ? t("yes") : no}</Mark>
                    {!festival.is_published && asked !== "show" && (
                      <Do disabled={busy} onClick={() => setAsked("show")}>
                        {t("show")}
                      </Do>
                    )}
                  </>
                }
              />
              {asked === "show" && (
                <Asked text={t("showAsk")} yes={t("showYes")} no={no} busy={busy} onYes={() => void setShown(true)} onNo={() => setAsked("")} />
              )}
              <PlainLine
                title={t("groups")}
                end={
                  <>
                    <Mark mood={empty ? "warn" : "ok"}>{empty ? no : t("yes")}</Mark>
                    {empty > 0 && asked !== "groups" && (
                      <Do disabled={busy} onClick={() => setAsked("groups")}>
                        {t("groupsHide")}
                      </Do>
                    )}
                  </>
                }
              >
                {empty > 0 ? t("groupsLeft", { count: empty }) : undefined}
              </PlainLine>
              {asked === "groups" && (
                <Asked text={tGames("hideHint")} yes={tGames("hideYes")} no={no} busy={busy} onYes={() => void hideGroups()} onNo={() => setAsked("")} />
              )}
              <OpenRow href={`/work/events/${slug}/games`} title={t("dates")}>
                {t("datesSub")}
              </OpenRow>
            </Rows>
          </section>
          {(festival.is_published || may.own) && (
            <section>
              <h2 className={PART}>{t("careful")}</h2>
              <Rows>
                {festival.is_published && asked !== "hide" && (
                  <PlainLine
                    title={t("draft")}
                    end={
                      <Do disabled={busy} onClick={() => setAsked("hide")}>
                        {tDesk("change")}
                      </Do>
                    }
                  >
                    {t("draftSub")}
                  </PlainLine>
                )}
                {asked === "hide" && (
                  <Asked text={t("draftAsk")} yes={t("draftYes")} no={no} busy={busy} onYes={() => void setShown(false)} onNo={() => setAsked("")} />
                )}
                <OpenRow href={deskHref(slug, "files", { part: "remove" })} title={t("empty")}>
                  {t("emptySub")}
                </OpenRow>
                {may.own && (
                  <OpenRow href={`/work/events/${slug}/delete`} title={t("delete")}>
                    {t("deleteSub")}
                  </OpenRow>
                )}
              </Rows>
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
