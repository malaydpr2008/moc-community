"use client";

import * as React from "react";
import { WifiOff } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { useAuth } from "@/components/domain/auth-provider";
import { useEventSchedule } from "@/components/domain/event-site/use-event-schedule";
import { useFestivalBundle } from "@/components/domain/event-site/use-festival-bundle";
import { useParticipantList } from "@/components/domain/event-site/use-participant-list";
import { PersonPhotosPart, usePersonPhotos } from "@/components/domain/photos/person-photos";
import { IdentityClaimSheet } from "@/components/domain/events/identity-claim-sheet";
import { SuggestEditSheet } from "@/components/domain/events/suggest-edit-sheet";
import { ShareButton } from "@/components/domain/ShareButton";
import { PAGE_TITLE, PlainList, PlainRow, TextLink } from "@/components/domain/site/plain-list";
import { ChannelLine } from "@/components/domain/site/whatsapp";
import { Button } from "@/components/ui/button";
import { timeInWords } from "@/lib/events/event-home";
import { gameNames, type PersonEntry } from "@/lib/events/participant-people";
import { othersWhoLook } from "@/lib/events/partner";
import { dayItems, isOver, itemsOfEntries, type DayItem } from "@/lib/events/schedule-day";
import type { ParticipantSheetRow } from "@/lib/events/sheet-api";
import { dayLabel, dayOf } from "@/lib/live";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

const PLAIN_BUTTON =
  "inline-flex min-h-12 items-center text-left text-base font-semibold text-primary underline underline-offset-4 hover:text-primary-strong";

/** One person: all their games, when and where, "this is me" (spec 038, story 3). */
export function PersonPage({ slug, number }: { slug: string; number: string }) {
  const t = useTranslations("people038");
  const locale = useLocale();
  const { session } = useAuth();
  const { data, people, state, reload } = useParticipantList(slug);
  const { data: schedule } = useEventSchedule(slug);
  const { bundle } = useFestivalBundle(slug, 60_000);
  const [claiming, setClaiming] = React.useState<ParticipantSheetRow | null>(null);
  const [claimSent, setClaimSent] = React.useState(false);
  const [editing, setEditing] = React.useState<ParticipantSheetRow | null>(null);
  const [choosing, setChoosing] = React.useState(false);

  const photos = usePersonPhotos(slug, number);
  // After two cards were joined, the old number still leads to the person.
  const person = [number, photos.data?.number ?? ""]
    .map((n) => people.find((p) => p.number && p.number.toLowerCase() === n.toLowerCase()))
    .find(Boolean);
  const items: DayItem[] = React.useMemo(
    () => (schedule && bundle ? dayItems(locale, schedule.tracks, bundle) : []),
    [schedule, bundle, locale],
  );

  if (!person) {
    return state === "loading" ? (
      <LoadingBox className="h-80 rounded-xl bg-secondary" />
    ) : (
      <div className="space-y-3">
        <h1 className={PAGE_TITLE}>{state === "error" ? t("loadError") : t("noSuchPerson")}</h1>
        {state === "error" && (
          <Button type="button" variant="outline" onClick={reload}>
            {t("tryAgain")}
          </Button>
        )}
        <p>
          <TextLink href={`/events/${slug}/participants`}>{t("allPeople")}</TextLink>
        </p>
      </div>
    );
  }

  const name = pickField(locale, person, "name");
  const village = pickField(locale, person, "village");

  /** The next time of an entry: from the schedule, else from its match. */
  const when = (entry: PersonEntry): string => {
    const next = itemsOfEntries(items, [entry]).find((i) => !isOver(i) && i.start);
    if (next?.start) {
      return [dayLabel(locale, dayOf(next.start)), timeInWords(locale, next.start), next.place]
        .filter(Boolean)
        .join(", ");
    }
    const match = (bundle?.matches ?? [])
      .filter(
        (m) =>
          m.scheduled_at &&
          (m.status === "SCHEDULED" || m.status === "IN_PROGRESS") &&
          (m.side_a_registration_id === entry.registrationId || m.side_b_registration_id === entry.registrationId),
      )
      .sort((a, b) => (a.scheduled_at ?? "").localeCompare(b.scheduled_at ?? ""))[0];
    if (!match?.scheduled_at) return "";
    return [dayLabel(locale, dayOf(match.scheduled_at)), timeInWords(locale, match.scheduled_at), match.court_or_table]
      .filter(Boolean)
      .join(", ");
  };

  const open = person.entries.filter((e) => !e.row.is_locked_for_draw);
  const canClaim = person.isUnclaimed && !person.claimPending && !claimSent && person.memberId !== null;

  const claim = () => {
    const row = person.entries[0]?.row;
    if (row) setClaiming({ ...row, members: row.members.filter((m) => m.member_id === person.memberId) });
  };
  const report = () => {
    if (open.length === 1 && open[0]) setEditing(open[0].row);
    else setChoosing((v) => !v);
  };

  return (
    <div className="max-w-2xl space-y-6">
      <div className="space-y-1">
        <h1 className={cn(PAGE_TITLE, "text-[30px]")}>{name}</h1>
        {village && <p className="text-[17px]">{village}</p>}
        <p className="text-muted-foreground">
          {t("personNumber", { number: person.number })}
          {person.isMe && <strong className="ml-2 text-success dark:text-emerald-400">{t("thisIsYou")}</strong>}
        </p>
      </div>

      {state === "offline" && (
        <p role="status" className="flex items-start gap-3 rounded-xl bg-secondary px-4 py-3 font-medium">
          <WifiOff className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          {t("offline")}
        </p>
      )}

      <PersonPhotosPart slug={slug} name={name} photos={photos} />

      <section>
        <h2 className="font-heading text-[19px] font-bold">{t("playsIn")}</h2>
        <PlainList>
          {person.entries.map((e) => {
            const time = when(e);
            const mates = e.mates.map((m) => pickField(locale, m, "name")).join(", ");
            return (
              <PlainRow
                key={e.registrationId}
                href={`/events/${slug}/activities/${e.moduleSlug}`}
                title={pickField(locale, e.row, "activity_name")}
              >
                <span className="block">
                  {pickField(locale, e.row, "category_name")}
                  {e.row.needs_partner ? `, ${t("needsPartner")}` : ""}
                </span>
                {mates && <span className="block">{t("with", { names: mates })}</span>}
                {time && <span className="block font-medium text-foreground">{time}</span>}
              </PlainRow>
            );
          })}
        </PlainList>
      </section>

      <div className="flex flex-col gap-2.5 sm:flex-row sm:flex-wrap">
        <ShareButton
          title={name}
          text={gameNames(person, locale).join(", ")}
          path={`/events/${slug}/people/${encodeURIComponent(person.number)}`}
        />
        <TextLink href={`/events/${slug}`}>{t("wholeEvent")}</TextLink>
      </div>

      <ChannelLine text="news" />

      <div className="flex flex-col items-start border-t border-border pt-2">
        {canClaim && (
          <button type="button" onClick={claim} className={PLAIN_BUTTON}>
            {t("thisIsMe")}
          </button>
        )}
        {(person.claimPending || claimSent) && <p className="py-3 font-medium">{t("claimPending")}</p>}
        {open.length > 0 ? (
          <button type="button" onClick={report} aria-expanded={open.length > 1 ? choosing : undefined} className={PLAIN_BUTTON}>
            {t("reportMistake")}
          </button>
        ) : (
          <p className="py-3 text-muted-foreground">{t("locked")}</p>
        )}
        {choosing && open.length > 1 && (
          <div className="w-full space-y-2 rounded-xl bg-secondary p-4">
            <p className="font-semibold">{t("whichGame")}</p>
            <div className="flex flex-wrap gap-2">
              {open.map((e) => (
                <Button key={e.registrationId} type="button" variant="outline" onClick={() => setEditing(e.row)}>
                  {pickField(locale, e.row, "activity_name")}, {pickField(locale, e.row, "category_name")}
                </Button>
              ))}
            </div>
          </div>
        )}
        {data?.can_direct_edit && (
          <TextLink href={`/events/${slug}/participants?view=games&q=${encodeURIComponent(person.number)}`}>
            {t("editStaff")}
          </TextLink>
        )}
      </div>

      <IdentityClaimSheet
        open={claiming !== null}
        onClose={() => setClaiming(null)}
        festivalSlug={slug}
        row={claiming}
        isSignedIn={session.authenticated}
        onSubmitted={() => setClaimSent(true)}
      />
      <SuggestEditSheet
        open={editing !== null}
        onClose={() => setEditing(null)}
        festivalSlug={slug}
        row={editing}
        activities={data?.filters.activities ?? []}
        categories={data?.filters.categories ?? []}
        availablePartnerPeers={othersWhoLook(data?.rows ?? [], editing)}
        isSignedIn={session.authenticated}
      />
    </div>
  );
}
