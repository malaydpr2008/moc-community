import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { InviteBox } from "@/components/domain/site/invite";
import { NOTHING_BOX, PAGE_TITLE } from "@/components/domain/site/plain-list";
import { WhatsAppBox } from "@/components/domain/site/whatsapp";
import { buildPageMetadata } from "@/lib/seo/metadata";
import { getSite } from "@/lib/site/server";
import { siteName } from "@/lib/site/shared";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "whatsapp" });
  return buildPageMetadata({ locale, path: "/whatsapp", title: t("title"), description: t("text") });
}

/** The channel and the group for everybody on one page (spec 053): to send on, for the poster and for small links. */
export default async function WhatsAppPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("whatsapp");
  const site = await getSite();
  return (
    <div className="mx-auto max-w-xl space-y-5">
      <h1 className={PAGE_TITLE}>{t("title")}</h1>
      {site.whatsappChannel || site.whatsappGroup ? (
        <>
          <WhatsAppBox title={t("missNothing")} />
          <InviteBox title={siteName(site, locale)} text={t("title")} path="/whatsapp" />
        </>
      ) : (
        <p className={NOTHING_BOX}>{t("soon")}</p>
      )}
    </div>
  );
}
