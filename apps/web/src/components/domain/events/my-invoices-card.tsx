"use client";

import type { ClaimRelationEnum, MyInvoices } from "@moc-community/api-client";
import { FileText } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useReplyError } from "@/components/domain/events/use-reply-error";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { fetchMyInvoices, invoicePath, removeMyChild } from "@/lib/events/invoice-api";
import { rupees } from "@/lib/events/invoice-labels";
import { submitIdentityClaim } from "@/lib/events/sheet-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

type FittingCard = MyInvoices["cards"][number];

const BUTTON = "min-h-12 rounded-lg px-4 text-base font-semibold disabled:opacity-60";
const MAIN = `${BUTTON} bg-primary text-primary-foreground`;
const OTHER = `${BUTTON} border border-border bg-card`;

/** Spec 034: my invoices and my children's, and the entries that carry my phone number and email. */
export function MyInvoicesCard({ hasPhone }: { hasPhone: boolean }) {
  const t = useTranslations("myInvoices");
  const locale = useLocale();
  const replyError = useReplyError();
  const [data, setData] = useState<MyInvoices | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [removing, setRemoving] = useState<string | null>(null);
  const [said, setSaid] = useState<{ text: string; bad?: boolean } | null>(null);

  const load = useCallback(async () => {
    const res = await orOffline(fetchMyInvoices());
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

  return (
    <Card id="my-invoices" className="scroll-mt-20">
      <CardHeader className="flex-row items-center gap-3 space-y-0">
        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-accent text-accent-foreground">
          <FileText className="h-5 w-5" aria-hidden="true" />
        </div>
        <div className="min-w-0 flex-1">
          <CardTitle className="text-lg">{t("title")}</CardTitle>
          <CardDescription className="text-base">{t("hint")}</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="space-y-4 text-base">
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
        {!failed && !data && <div className="h-24 animate-pulse rounded-xl bg-muted" />}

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

        {(data?.people ?? []).map((person) => {
          const linkId = person.link_id;
          return (
            <section key={person.member_id} className="space-y-2">
              <h3 className="break-words font-bold">
                {pickField(locale, person, "name")}
                {!linkId && <span className="font-normal text-muted-foreground"> ({t("me")})</span>}
              </h3>
              {person.events.length === 0 && (
                <p className="text-muted-foreground">
                  {t("noEntry")}{" "}
                  <Link href="/events" className="font-semibold text-primary underline">
                    {t("seeEvents")}
                  </Link>
                </p>
              )}
              {person.events.map((e) => (
                <Link
                  key={e.slug}
                  href={invoicePath(e.slug, linkId ? { memberId: person.member_id } : {})}
                  className="block space-y-1 rounded-xl border border-border bg-background p-3 hover:border-primary"
                >
                  <span className="flex items-baseline justify-between gap-3 font-semibold">
                    <span className="min-w-0 break-words">{pickField(locale, e, "title")}</span>
                    <span className="whitespace-nowrap tabular-nums">
                      {e.state === "TO_PAY" ? rupees(e.total) : t(`state.${e.state}`)}
                    </span>
                  </span>
                  <span className="block break-words text-muted-foreground">
                    {e.games.map((g) => pickField(locale, g, "name")).join(", ")}
                  </span>
                  <span className="flex items-center gap-2 pt-1 font-semibold text-primary">
                    <FileText className="h-5 w-5 shrink-0" aria-hidden="true" />
                    {t("open")}
                  </span>
                </Link>
              ))}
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
      </CardContent>
    </Card>
  );
}
