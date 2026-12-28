"use client";

import type { EventPeople, EventPerson, MaybeSamePair } from "@moc-community/api-client";
import { ArrowLeft, Download, Phone, Printer, UserPlus } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useState } from "react";

import { Pick } from "@/components/domain/event-desk/bits";
import { DocumentHeader } from "@/components/domain/events/document-header";
import { PartnerSheet } from "@/components/domain/events/partner-sheet";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { decidePair, fetchPeople, makePeopleCards } from "@/lib/events/people-api";
import { downloadPeopleList } from "@/lib/events/ops-api";
import { allGames, groupFromPeople } from "@/lib/events/partner";
import { isLooking, type PeopleFilter, peopleShown } from "@/lib/events/people-list";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

const FILTERS: PeopleFilter[] = ["all", "partner", "same", "over", "several", "sharing", "nodob", "nophone"];
/** So many people at once on the screen; paper gets all. */
const FIRST = 30;
const PLAIN_BUTTON =
  "inline-flex min-h-12 items-center justify-center gap-2 rounded-[10px] border border-stone-400 bg-card px-4 text-base font-bold hover:border-primary dark:border-stone-600 disabled:opacity-60";
const MAIN_BUTTON =
  "inline-flex min-h-12 items-center justify-center rounded-[10px] bg-foreground px-4 text-base font-bold text-background disabled:opacity-60";

function Games({ person }: { person: EventPerson }) {
  const t = useTranslations("eventPeople");
  const locale = useLocale();
  if (allGames(person).length === 0) return <p className="text-base text-muted-foreground">{t("noGame")}</p>;
  return (
    <dl className="space-y-1 text-base">
      {(["games", "cultural", "fun"] as const).map((kind) =>
        person[kind].length === 0 ? null : (
          <div key={kind} className="flex flex-wrap gap-x-2">
            <dt className="text-muted-foreground">
              {t(`kind.${kind}`)} ({person[kind].length}):
            </dt>
            <dd className="min-w-0 break-words font-medium">
              {person[kind]
                .map((g) => `${pickField(locale, g, "name")} (${pickField(locale, g, "group")})`)
                .join(", ")}
            </dd>
          </div>
        ),
      )}
    </dl>
  );
}

function Who({ person }: { person: EventPerson }) {
  const t = useTranslations("eventPeople");
  const locale = useLocale();
  return (
    <div className="min-w-0 space-y-1">
      <p className="break-words text-base font-bold">
        {pickField(locale, person, "name")}
        {person.village_unit && (
          <span className="font-normal text-muted-foreground">
            {" "}
            · {pickField(locale, person, "village_unit")}
          </span>
        )}
        {person.person_number && (
          <span className="font-mono font-normal text-muted-foreground"> · {person.person_number}</span>
        )}
      </p>
      {person.father_or_spouse_name && (
        <p className="break-words text-base text-muted-foreground print:hidden">
          {t("father", { name: person.father_or_spouse_name })}
        </p>
      )}
      {person.phone && (
        <a
          href={`tel:${person.phone}`}
          className="inline-flex min-h-12 items-center gap-2 text-base font-semibold text-primary print:hidden"
        >
          <Phone className="h-4 w-4" aria-hidden="true" />
          {person.phone}
        </a>
      )}
    </div>
  );
}

function PairCard({
  pair,
  busy,
  onDecide,
}: {
  pair: MaybeSamePair;
  busy: boolean;
  onDecide: (decision: "SAME" | "DIFFERENT") => void;
}) {
  const t = useTranslations("eventPeople");
  const [asking, setAsking] = useState(false);
  return (
    <li className="space-y-3 rounded-xl border border-amber-300 bg-card p-4 dark:border-amber-800">
      <p className="text-base font-semibold">
        {t(pair.sure ? "sure" : `why.${pair.why}`)}
        {pair.together_over_limit && (
          <span className="block text-rose-700 dark:text-rose-300">{t("togetherOver")}</span>
        )}
      </p>
      <div className="grid gap-3 sm:grid-cols-2">
        {[pair.one, pair.two].map((person) => (
          <div key={person.member_id} className="space-y-2 rounded-lg border border-border p-3">
            <Who person={person} />
            <Games person={person} />
          </div>
        ))}
      </div>
      {asking ? (
        <div role="alert" className="space-y-3 rounded-lg bg-muted/50 p-3">
          <p className="text-base font-semibold">{t("joinAsk")}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={busy} onClick={() => onDecide("SAME")} className={MAIN_BUTTON}>
              {t(busy ? "saving" : "joinYes")}
            </button>
            <button type="button" disabled={busy} onClick={() => setAsking(false)} className={PLAIN_BUTTON}>
              {t("cancel")}
            </button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={busy} onClick={() => setAsking(true)} className={MAIN_BUTTON}>
            {t("same")}
          </button>
          <button type="button" disabled={busy} onClick={() => onDecide("DIFFERENT")} className={PLAIN_BUTTON}>
            {t("different")}
          </button>
        </div>
      )}
    </li>
  );
}

/** Spec 037 (FR-012): two games cannot be at the same time when they share players. */
function Sharing({ data }: { data: EventPeople }) {
  const t = useTranslations("eventPeople");
  const locale = useLocale();
  const byId = new Map(data.people.map((p) => [p.member_id, p]));
  if (data.sharing.length === 0) {
    return (
      <p className="rounded-xl border border-dashed border-border p-6 text-center text-base">
        {t("noSharing")}
      </p>
    );
  }
  return (
    <div className="space-y-3">
      <p className="text-base">{t("sharingHint")}</p>
      <ul className="space-y-2">
        {data.sharing.map((pair, i) => (
          <li key={i} className="rounded-xl border border-border bg-card p-3 print:break-inside-avoid">
            <p className="break-words text-base font-bold">
              {pickField(locale, pair.one, "name")} + {pickField(locale, pair.two, "name")}:{" "}
              {t("sharingCount", { count: pair.member_ids.length })}
            </p>
            <p className="break-words text-base text-muted-foreground">
              {pair.member_ids
                .map((id) => byId.get(id))
                .filter((p) => p !== undefined)
                .map((p) => pickField(locale, p, "name"))
                .join(", ")}
            </p>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Spec 033 (FR-015): everyone once, with all their games, and who may be on the list twice. */
export function EventPeoplePage({
  slug,
  embedded = false,
  find = "",
}: {
  slug: string;
  /** Under the tabs of Entries: without its own title and way back. */
  embedded?: boolean;
  /** A name that somebody looked for in the search box of the event. */
  find?: string;
}) {
  const t = useTranslations("eventPeople");
  const tPartner = useTranslations("partner");
  const locale = useLocale();
  const [data, setData] = useState<EventPeople | null>(null);
  const [problem, setProblem] = useState<"denied" | "failed" | null>(null);
  const [filter, setFilter] = useState<PeopleFilter>("all");
  const [words, setWords] = useState(find);
  useEffect(() => {
    if (!find) return;
    setWords(find);
    setFilter("all");
  }, [find]);
  const [count, setCount] = useState(FIRST);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ bad: boolean; text: string } | null>(null);
  /** Whose partner is being chosen, and in which group. */
  const [partnerFor, setPartnerFor] = useState<{ person: EventPerson; game: EventPerson["games"][number] } | null>(null);

  const load = useCallback(async () => {
    const res = await orOffline(fetchPeople(slug));
    if (res.ok && res.data) {
      setData(res.data);
      setProblem(null);
    } else setProblem(res.status === 401 || res.status === 403 ? "denied" : "failed");
  }, [slug]);

  useEffect(() => {
    void load();
  }, [load]);

  const shown = useMemo(() => peopleShown(data?.people ?? [], filter, words), [data, filter, words]);

  const refused = (status: number, code: string) =>
    setMessage({
      bad: true,
      text: t.has(`error.${code}`)
        ? t(`error.${code}`)
        : t(status === 403 ? "error.forbidden" : status === 0 ? "error.offline" : "error.failed"),
    });

  const decide = async (pair: MaybeSamePair, decision: "SAME" | "DIFFERENT") => {
    setBusy(true);
    setMessage(null);
    const res = await orOffline(
      decidePair(slug, { a: pair.one.member_id, b: pair.two.member_id, decision }),
    );
    setBusy(false);
    if (res.ok && res.data) {
      setData(res.data);
      setMessage({ bad: false, text: t(decision === "SAME" ? "joined" : "keptApart") });
    } else refused(res.status, String(res.errorBody?.code ?? ""));
  };

  const giveCards = async () => {
    setBusy(true);
    setMessage(null);
    const res = await orOffline(makePeopleCards(slug));
    setBusy(false);
    if (!res.ok || !res.data) return refused(res.status, String(res.errorBody?.code ?? ""));
    setMessage({ bad: false, text: t("cardsMade", { count: res.data.made }) });
    await load();
  };

  const download = async () => {
    setBusy(true);
    setMessage(null);
    const res = await downloadPeopleList(slug);
    setBusy(false);
    if (!res.ok) refused(res.status, "");
  };

  if (problem === "denied") {
    return (
      <p className="mx-auto max-w-3xl rounded-xl border border-border bg-card p-5 text-base">
        {t("denied")}
      </p>
    );
  }

  const gameName = (g: EventPerson["games"][number]) => `${pickField(locale, g, "name")} (${pickField(locale, g, "group")})`;
  const partnerGroup = data && partnerFor ? groupFromPeople(data.people, partnerFor.game.group_id, partnerFor.person.member_id) : null;

  const counts = data && {
    all: data.counts.people,
    partner: data.people.filter(isLooking).length,
    over: data.counts.over_limit,
    same: data.counts.maybe_same,
    several: data.counts.several,
    sharing: data.sharing.length,
    nodob: data.counts.no_birth_date,
    nophone: data.counts.no_phone,
  };

  return (
    <div className={cn("space-y-5 print:max-w-none", !embedded && "mx-auto max-w-3xl pb-10")}>
      {!embedded && <Link
        href={`/work/events/${slug}`}
        className="desk-back inline-flex min-h-12 items-center gap-2 text-base font-semibold text-muted-foreground hover:text-foreground print:hidden"
      >
        <ArrowLeft className="h-5 w-5" aria-hidden="true" />
        {t("back")}
      </Link>}
      <header className={cn("space-y-1", embedded && "hidden print:block")}>
        <DocumentHeader slug={slug} lang={locale === "hi" ? "hi" : "en"} className="hidden print:flex" />
        <h1 className="font-heading text-2xl font-bold">{t("title")}</h1>
        <p className="text-base text-muted-foreground print:hidden">{t("hint")}</p>
      </header>

      {problem === "failed" && (
        <p role="alert" className="text-base">
          {t("loadFailed")}{" "}
          <button type="button" onClick={() => void load()} className="min-h-12 font-semibold text-primary underline">
            {t("tryAgain")}
          </button>
        </p>
      )}
      {!data && !problem && (
        <LoadingBox className="h-40 rounded-xl border border-border bg-card" />
      )}

      {data && counts && (
        <>
          <div className="flex flex-wrap gap-2.5 print:hidden">
            <Pick
              label={t("filterLabel")}
              value={filter}
              onChange={(v) => setFilter(v as PeopleFilter)}
              className="flex-[1_1_240px] sm:max-w-sm"
              options={FILTERS.map((f) => ({ value: f, text: `${t(`filter.${f}`)} (${counts[f]})` }))}
            />
            {counts.same > 0 && filter !== "same" && (
              <button type="button" onClick={() => setFilter("same")} className={PLAIN_BUTTON}>
                {t("lookAtSame", { count: counts.same })}
              </button>
            )}
          </div>

          {message && (
            <p
              role={message.bad ? "alert" : "status"}
              className={cn(
                "rounded-xl border p-3 text-base font-semibold print:hidden",
                message.bad
                  ? "border-rose-300 bg-rose-50 text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-100"
                  : "border-emerald-300 bg-emerald-50 text-emerald-950 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-100",
              )}
            >
              {message.text}
            </p>
          )}

          {data.typed_only.length > 0 && (
            <section className="space-y-3 rounded-xl border border-amber-300 bg-card p-4 print:hidden dark:border-amber-800">
              <p className="text-base font-semibold">
                {t("typedOnly", { count: data.typed_only.length })}
              </p>
              <p className="break-words text-base text-muted-foreground">
                {data.typed_only.map((p) => p.name).join(", ")}
              </p>
              <button type="button" disabled={busy} onClick={() => void giveCards()} className={MAIN_BUTTON}>
                {t("makeCards")}
              </button>
            </section>
          )}

          {filter === "sharing" ? (
            <Sharing data={data} />
          ) : filter === "same" ? (
            data.pairs.length === 0 ? (
              <p className="rounded-xl border border-dashed border-border p-6 text-center text-base">
                {t("noPairs")}
              </p>
            ) : (
              <ul className="space-y-3">
                {data.pairs.map((pair) => (
                  <PairCard
                    key={`${pair.one.member_id}-${pair.two.member_id}`}
                    pair={pair}
                    busy={busy}
                    onDecide={(decision) => void decide(pair, decision)}
                  />
                ))}
              </ul>
            )
          ) : (
            <>
              <div className="flex flex-wrap items-end gap-3 print:hidden">
                <label className="block min-w-0 flex-1 space-y-1">
                  <span className="text-base font-medium">{t("search")}</span>
                  <input
                    type="search"
                    value={words}
                    onChange={(e) => setWords(e.target.value)}
                    placeholder={t("searchHint")}
                    className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                  />
                </label>
                <button
                  type="button"
                  disabled={shown.length === 0}
                  onClick={() => window.print()}
                  className={PLAIN_BUTTON}
                >
                  <Printer className="h-5 w-5" aria-hidden="true" />
                  {t("print", { count: shown.length })}
                </button>
                <button type="button" disabled={busy} onClick={() => void download()} className={PLAIN_BUTTON}>
                  <Download className="h-5 w-5" aria-hidden="true" />
                  {t("download")}
                </button>
                <p className="w-full text-base text-muted-foreground">{t("downloadHint")}</p>
              </div>
              {shown.length === 0 ? (
                <p className="rounded-xl border border-dashed border-border p-6 text-center text-base">
                  {t("empty")}
                </p>
              ) : (
                <ul className="space-y-2">
                  {shown.map((person, i) => (
                    <li
                      key={person.member_id}
                      className={cn(
                        i >= count && "hidden print:block",
                        "space-y-2 rounded-xl border bg-card p-3 print:break-inside-avoid",
                        person.over_limit ? "border-rose-400" : "border-border",
                      )}
                    >
                      <Who person={person} />
                      {person.over_limit && (
                        <p className="text-base font-bold text-rose-700 dark:text-rose-300">
                          {t("overLimit")}
                        </p>
                      )}
                      <Games person={person} />
                      {allGames(person)
                        .filter((g) => g.looking_entry)
                        .map((g) => (
                          <div key={g.group_id}>
                            <p className="hidden print:block">
                              {t("looking")}: {gameName(g)}
                            </p>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => {
                                setMessage(null);
                                setPartnerFor({ person, game: g });
                              }}
                              className={cn(PLAIN_BUTTON, "bg-accent text-left text-accent-foreground print:hidden dark:border-stone-600")}
                            >
                              <UserPlus className="h-5 w-5 shrink-0" aria-hidden="true" />
                              <span className="min-w-0 break-words py-1">
                                {t("looking")}: {gameName(g)}
                              </span>
                            </button>
                            {g.wished_partner && <p className="break-words pt-1 text-base">{tPartner("wish", { name: g.wished_partner })}</p>}
                          </div>
                        ))}
                    </li>
                  ))}
                </ul>
              )}
              {shown.length > count && (
                <button type="button" onClick={() => setCount(shown.length)} className={cn(PLAIN_BUTTON, "w-full print:hidden")}>
                  {t("showAll", { count: shown.length })}
                </button>
              )}
            </>
          )}
        </>
      )}
      {partnerFor?.game.looking_entry && partnerGroup && (
        <PartnerSheet
          key={partnerFor.game.looking_entry}
          groupId={partnerFor.game.group_id}
          groupName={gameName(partnerFor.game)}
          entryId={partnerFor.game.looking_entry}
          name={pickField(locale, partnerFor.person, "name")}
          looking={partnerGroup.looking.map((l) => ({ entry: l.entry, person: l.person, name: pickField(locale, l, "name"), otherName: locale === "hi" ? l.name : l.name_hi, village: l.village_unit }))}
          wish={partnerFor.game.wished_partner}
          inGroup={partnerGroup.inGroup}
          onClose={() => {
            setPartnerFor(null);
            void load();
          }}
          onSaved={(pair) => {
            setPartnerFor(null);
            setMessage({ bad: false, text: t("pairSaved", { pair }) });
            void load();
          }}
        />
      )}
    </div>
  );
}
