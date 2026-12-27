"use client";

import { Lock, MessageCircle } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { GREEN_BUTTON, useWhatsApp } from "@/components/domain/site/whatsapp";
import { SECTION_TITLE } from "@/components/domain/site/plain-list";
import { useOpened } from "@/components/domain/use-opened";

const LINE_BUTTON =
  "inline-flex min-h-12 w-full items-center justify-center rounded-[10px] border border-border bg-card px-5 text-base font-semibold hover:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:w-auto";

/**
 * The volunteers' WhatsApp group. The server sends the link only to approved people who are not
 * under 18. Before WhatsApp opens for the first time, the page says that numbers are seen there.
 * It may also be the group that the website offers to all (ADR 0031): then its link is no secret,
 * and whoever opened it on another page has opened it here too.
 */
export function TeamGroup({ slug, link }: { slug: string; link: string }) {
  const t = useTranslations("volunteer.group");
  const tAll = useTranslations("whatsapp");
  const { group } = useWhatsApp();
  const forAll = group?.link === link ? group : null;
  const [ownOpened, noteOwn] = useOpened(`moc:volunteer-group:${slug}`);
  const opened = forAll ? forAll.opened : ownOpened;
  const note = forAll ? forAll.open : noteOwn;
  const [asking, setAsking] = React.useState(false);

  const out = (className: string, children: React.ReactNode) => (
    <a
      href={link}
      target="_blank"
      rel="noopener noreferrer"
      onClick={() => {
        note();
        setAsking(false);
      }}
      className={className}
    >
      {children}
    </a>
  );

  return (
    <div className="space-y-2.5">
      {asking ? (
        <section role="status" className="space-y-3 rounded-[14px] bg-amber-50 p-4 dark:bg-amber-950/40">
          <h2 className={SECTION_TITLE}>{t("sureTitle")}</h2>
          <p>{t("sureText")}</p>
          <div className="flex flex-col gap-2 sm:flex-row">
            {out(
              GREEN_BUTTON,
              <>
                <MessageCircle className="h-5 w-5 shrink-0" aria-hidden="true" />
                {t("yes")}
              </>,
            )}
            <button type="button" onClick={() => setAsking(false)} className={LINE_BUTTON}>
              {t("notNow")}
            </button>
          </div>
        </section>
      ) : opened ? (
        <section className="space-y-3 rounded-[14px] border border-border p-4">
          <h2 className={SECTION_TITLE}>{t("title")}</h2>
          <p role="status">{forAll ? tAll("opened.group") : t("opened")}</p>
          {out(LINE_BUTTON, t("again"))}
        </section>
      ) : (
        <section className="space-y-3 rounded-[14px] border-2 border-[#0b6b4b] p-4">
          <h2 className={SECTION_TITLE}>{t("title")}</h2>
          <p>{t("text")}</p>
          <button type="button" onClick={() => setAsking(true)} className={GREEN_BUTTON}>
            <MessageCircle className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("join")}
          </button>
        </section>
      )}
      {!forAll && (
        <p className="flex gap-2.5 text-muted-foreground">
          <Lock className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          {t("onlyTeam")}
        </p>
      )}
    </div>
  );
}
