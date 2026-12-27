"use client";

import { ArrowLeft, Printer } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { QrCode } from "@/components/domain/control/match-code";
import { DocumentHeader } from "@/components/domain/events/document-header";
import { BUTTON, DARK, LINE } from "@/components/domain/news/bits";
import { NOTHING_BOX, PAGE_TITLE } from "@/components/domain/site/plain-list";
import { useWhatsApp } from "@/components/domain/site/whatsapp";
import { Link } from "@/i18n/routing";
import { cn } from "@/lib/utils";

/**
 * One sheet for walls. The code of the channel opens WhatsApp itself, also while this website is away. That of the group
 * opens our page: the link of a group can change, and then the sheets on the walls still work.
 */
export function WhatsAppPoster({ slug }: { slug: string }) {
  const t = useTranslations("whatsapp.poster");
  const tPrint = useTranslations("photos.poster");
  const locale = useLocale();
  const { channel, group } = useWhatsApp();
  const page = `${locale === "hi" ? "/hi" : ""}/whatsapp`;
  const [host, setHost] = React.useState("");
  React.useEffect(() => setHost(window.location.host), []);

  return (
    <div className="mx-auto max-w-xl space-y-5 pb-10 print:max-w-none print:p-0">
      <header className="space-y-3 print:hidden">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        <p className="text-muted-foreground">{t("hint")}</p>
        <div className="grid gap-2 sm:grid-cols-2">
          {(channel || group) && (
            <button type="button" onClick={() => window.print()} className={cn(BUTTON, DARK)}>
              <Printer className="h-5 w-5 shrink-0" aria-hidden="true" />
              {tPrint("print")}
            </button>
          )}
          <Link href={`/work/events/${slug}/paperwork`} className={cn(BUTTON, LINE)}>
            <ArrowLeft className="h-5 w-5 shrink-0" aria-hidden="true" />
            {tPrint("back")}
          </Link>
        </div>
      </header>
      {channel || group ? (
        <section className="space-y-5 rounded-xl border border-border bg-white p-5 text-black print:space-y-[9mm] print:border-0 print:p-0">
          <DocumentHeader slug={slug} lang={locale === "hi" ? "hi" : "en"} className="mb-0" />
          <p className="text-balance text-center font-heading text-2xl font-extrabold leading-tight print:text-[32pt]">{t("head")}</p>
          {channel && <Way path={channel.link} name={t("channel")} text={t("channelText")} large />}
          {group && <Way path={page} name={t("group")} text={t("groupText")} />}
          <p className="break-words text-center font-semibold print:text-[15pt]">{t("address", { address: host + page })}</p>
        </section>
      ) : (
        <p className={NOTHING_BOX}>{t("empty")}</p>
      )}
    </div>
  );
}

function Way({ path, name, text, large = false }: { path: string; name: string; text: string; large?: boolean }) {
  return (
    <div className="flex items-center gap-4 border-t border-stone-300 pt-5 print:gap-[9mm] print:pt-[9mm]">
      <QrCode path={path} label={name} className={cn("shrink-0", large ? "w-36 print:w-[92mm]" : "w-28 print:w-[62mm]")} />
      <div className="min-w-0 space-y-1 print:space-y-[3mm]">
        <p className={cn("font-heading text-xl font-extrabold leading-tight", large ? "print:text-[30pt]" : "print:text-[24pt]")}>{name}</p>
        <p className="break-words print:text-[17pt] print:leading-snug">{text}</p>
      </div>
    </div>
  );
}
