"use client";

import { useLocale, useTranslations } from "next-intl";

import { ShareButton } from "@/components/domain/ShareButton";
import { useSite } from "@/components/domain/site-provider";
import { pickField } from "@/lib/pick";
import { siteName, sitePlatformLine } from "@/lib/site/shared";

/** Asks the visitor to tell others: one line, a strong WhatsApp button and the phone's own share. */
export function InviteBox({ title, text, path }: { title: string; text?: string; path: string }) {
  const t = useTranslations("share");
  return (
    <section className="space-y-3 rounded-[14px] bg-accent p-4.5 print:hidden">
      <div>
        <h2 className="font-heading text-[19px] font-bold">{t("inviteTitle")}</h2>
        <p>{t("inviteHint")}</p>
      </div>
      <ShareButton look="invite" title={title} text={text} path={path} />
    </section>
  );
}

/** The same for the whole website, where no event is on the screen. Only here a message says what the site is. */
export function SiteInvite() {
  const locale = useLocale();
  const { site } = useSite();
  return <InviteBox title={siteName(site, locale)} text={sitePlatformLine(site, locale)} path="/" />;
}

/** Shares one page of the event on the screen. A test event has no public link, so it shows nothing. */
export function EventPageShare({ page, title }: { page: string; title: string }) {
  const locale = useLocale();
  const { viewed } = useSite();
  if (!viewed?.sections) return null;
  return (
    <ShareButton title={pickField(locale, viewed, "title")} text={title} path={`/events/${viewed.slug}/${page}`} />
  );
}

/** After an entry is sent: the invitation to the event itself, never with the person's name in it. */
export function EventInvite() {
  const t = useTranslations("share");
  const locale = useLocale();
  const { viewed } = useSite();
  if (!viewed?.sections) return null;
  return (
    <InviteBox title={pickField(locale, viewed, "title")} text={t("inviteText")} path={`/events/${viewed.slug}`} />
  );
}
