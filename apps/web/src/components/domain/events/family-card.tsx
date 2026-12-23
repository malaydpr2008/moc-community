"use client";

import type { ClaimRelationEnum, MyFamily } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useReplyError } from "@/components/domain/events/use-reply-error";
import { SECTION_TITLE } from "@/components/domain/site/plain-list";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { fetchMyFamily, removeMyChild } from "@/lib/events/people-api";
import { submitIdentityClaim } from "@/lib/events/sheet-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

type FittingCard = MyFamily["cards"][number];

const BUTTON = "min-h-12 rounded-lg px-4 text-base font-semibold disabled:opacity-60";
const MAIN = `${BUTTON} bg-primary text-primary-foreground`;
const OTHER = `${BUTTON} border border-border bg-card`;

/**
 * My children and their games, my own entries that still wait for approval, and entries that carry my
 * phone number and email. My approved entries are in `MyEntriesCard`.
 */
export function FamilyCard({ hasPhone, onLinked }: { hasPhone: boolean; onLinked: () => void }) {
  const t = useTranslations("family");
  const locale = useLocale();
  const replyError = useReplyError();
  const [data, setData] = useState<MyFamily | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [removing, setRemoving] = useState<string | null>(null);
  const [said, setSaid] = useState<{ text: string; bad?: boolean } | null>(null);

  const load = useCallback(async () => {
    const res = await orOffline(fetchMyFamily());
    setFailed(!res.ok);
    if (res.ok && res.data) setData(res.data);
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const link = async (card: FittingCard, relation: ClaimRelationEnum) => {
    setBusy(true);
    setSaid(null);
    const res = await orOffline(
      submitIdentityClaim(card.event_slug, { target_member_id: card.member_id, relation }),
    );
    if (res.ok && res.data) {
      const name = pickField(locale, card, "name");
      setSaid({ text: t(res.data.status === "APPROVED" ? "linked" : "waits", { name }) });
      if (res.data.status === "APPROVED") onLinked();
      await load();
    } else {
      const again = res.errorBody?.code === "duplicate_pending_claim";
      setSaid({ text: again ? t("alreadyAsked") : replyError(res, t("failed")), bad: !again });
    }
    setBusy(false);
  };

  const remove = async (linkId: string) => {
    setBusy(true);
    setSaid(null);
    const res = await orOffline(removeMyChild(linkId));
    if (res.ok) {
      setRemoving(null);
      setSaid({ text: t("removed") });
      await load();
    } else setSaid({ text: replyError(res, t("failed")), bad: true });
    setBusy(false);
  };

  // My approved entries have their own list above; here only what still waits for approval.
  const people = (data?.people ?? []).flatMap((p) => {
    if (p.link_id) return [p];
    const events = p.events
      .map((e) => ({ ...e, games: e.games.filter((g) => g.waiting) }))
      .filter((e) => e.games.length > 0);
    return events.length > 0 ? [{ ...p, events }] : [];
  });

  return (
    <section id="family" className="scroll-mt-20 space-y-3 border-t border-border pt-6">
      <h2 className={SECTION_TITLE}>{t("title")}</h2>
      <p className="text-muted-foreground">{t("hint")}</p>
      <div className="space-y-4 text-base">
        {said && (
          <p
            role={said.bad ? "alert" : "status"}
            className={cn(
              "rounded-lg border px-3 py-2 font-medium",
              said.bad
                ? "border-rose-300 bg-rose-50 text-rose-900 dark:bg-rose-950/50 dark:text-rose-100"
                : "border-emerald-300 bg-emerald-50 text-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-100",
            )}
          >
            {said.text}
          </p>
        )}
        {failed && !data && (
          <p role="alert">
            {t("loadFailed")}{" "}
            <button type="button" onClick={() => void load()} className="min-h-12 font-semibold text-primary underline">
              {t("tryAgain")}
            </button>
          </p>
        )}
        {!failed && !data && <LoadingBox className="h-24 rounded-xl bg-muted" />}

        {(data?.cards ?? []).map((card) => (
          <section key={card.member_id} className="space-y-3 rounded-xl border-2 border-primary/50 bg-primary/5 p-3">
            <h3 className="break-words font-bold">{t("cardAsk", { name: pickField(locale, card, "name") })}</h3>
            <p className="break-words text-muted-foreground">
              {[
                pickField(locale, card, "village_unit"),
                pickField(locale, card, "event_title"),
                card.games.map((g) => pickField(locale, g, "name")).join(", "),
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
            <div className="grid gap-2 sm:grid-cols-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void link(card, "CHILD")}
                className={cn(card.maybe_me ? OTHER : MAIN, card.maybe_me && "sm:order-2")}
              >
                {t("myChild")}
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void link(card, "SELF")}
                className={card.maybe_me ? MAIN : OTHER}
              >
                {t("thisIsMe")}
              </button>
            </div>
          </section>
        ))}

        {people.map((person) => {
          const linkId = person.link_id;
          return (
            <section key={person.member_id} className="space-y-2">
              <h3 className="break-words font-bold">
                {pickField(locale, person, "name")}
                {!linkId && <span className="font-normal text-muted-foreground"> ({t("me")})</span>}
              </h3>
              {person.events.length === 0 && <p className="text-muted-foreground">{t("noEntry")}</p>}
              {person.events.map((e) => {
                const title = pickField(locale, e, "title");
                return (
                  <div key={e.slug}>
                    <p className="break-words font-semibold">
                      {e.on_list && person.person_number ? (
                        <Link
                          href={`/events/${e.slug}/people/${encodeURIComponent(person.person_number)}`}
                          prefetch={false}
                          className="inline-flex min-h-12 items-center text-primary underline underline-offset-4"
                        >
                          {title}
                        </Link>
                      ) : (
                        title
                      )}
                    </p>
                    <p className="break-words text-muted-foreground">
                      {e.games
                        .map((g) => {
                          const name = pickField(locale, g, "name");
                          return g.waiting ? t("waiting", { game: name }) : name;
                        })
                        .join(", ")}
                    </p>
                  </div>
                );
              })}
              {linkId &&
                (removing === linkId ? (
                  <div className="space-y-2 rounded-xl border border-border p-3">
                    <p>{t("removeAsk", { name: pickField(locale, person, "name") })}</p>
                    <div className="grid grid-cols-2 gap-2">
                      <button type="button" disabled={busy} onClick={() => void remove(linkId)} className={MAIN}>
                        {t("removeYes")}
                      </button>
                      <button type="button" onClick={() => setRemoving(null)} className={OTHER}>
                        {t("removeNo")}
                      </button>
                    </div>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => setRemoving(linkId)}
                    className="min-h-12 font-semibold text-muted-foreground underline"
                  >
                    {t("remove")}
                  </button>
                ))}
            </section>
          );
        })}

        {data && (
          <p className="border-t border-border pt-3 text-muted-foreground">
            {!hasPhone && (
              <>
                {t("addPhone")}{" "}
                <a href="#phone" className="font-semibold text-primary underline">
                  {t("addPhoneLink")}
                </a>{" "}
              </>
            )}
            {t("notHere")}
          </p>
        )}
      </div>
    </section>
  );
}
