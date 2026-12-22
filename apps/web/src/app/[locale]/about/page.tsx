import type { Metadata } from "next";
import { MessageCircle, Phone } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { ChannelLink } from "@/components/domain/site/channel";
import { SiteInvite } from "@/components/domain/site/invite";
import { buildPageMetadata } from "@/lib/seo/metadata";
import { getSite } from "@/lib/site/server";
import {
  siteAbout,
  siteName,
  sitePlatformLine,
  sitePurpose,
  siteTagline,
} from "@/lib/site/shared";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "site.about" });
  return buildPageMetadata({ locale, path: "/about", title: t("title") });
}

/** About the samaj (spec 015 FR-009): its text, logo, cover and contact, all from the site settings. */
export default async function AboutPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("site.about");
  const tf = await getTranslations("footer");
  const site = await getSite();
  const name = siteName(site, locale);
  const about = siteAbout(site, locale);
  const tagline = siteTagline(site, locale);
  const platformLine = sitePlatformLine(site, locale);
  const purpose = sitePurpose(site, locale);
  const whatsapp = site.whatsapp.replace(/\D/g, "");

  return (
    <article className="mx-auto max-w-3xl space-y-6">
      {site.coverUrl && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={site.coverUrl} alt="" className="aspect-[16/7] w-full rounded-2xl object-cover" />
      )}
      <header className="flex items-center gap-4">
        {site.logoUrl && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={site.logoUrl} alt="" className="h-16 w-16 rounded-xl object-cover" />
        )}
        <div>
          <h1 className="font-heading text-[26px] font-extrabold leading-tight tracking-tight lg:text-[34px]">{name}</h1>
          {tagline && <p className="mt-1 text-muted-foreground">{tagline}</p>}
        </div>
      </header>
      {about ? (
        <div className="space-y-4 text-base leading-relaxed">
          {about.split(/\n{2,}/).map((para, i) => (
            <p key={i} className="whitespace-pre-line">
              {para}
            </p>
          ))}
        </div>
      ) : (
        <p className="rounded-xl bg-secondary p-5">
          {t("empty")}
        </p>
      )}
      {(platformLine || purpose) && (
        <section className="space-y-2 border-t border-border pt-5">
          <h2 className="font-heading text-lg font-bold">{t("thisWebsite")}</h2>
          {platformLine && <p className="text-base font-semibold text-primary">{platformLine}</p>}
          {purpose && <p className="whitespace-pre-line text-base leading-relaxed">{purpose}</p>}
        </section>
      )}
      {(site.contactPhone || whatsapp || site.whatsappChannel) && (
        <section className="space-y-3">
          <h2 className="font-heading text-lg font-bold">{t("contact")}</h2>
          <div className="flex flex-wrap gap-2">
            {site.contactPhone && (
              <a
                href={`tel:${site.contactPhone.replace(/[^\d+]/g, "")}`}
                className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-card px-4 text-base font-semibold hover:bg-secondary"
              >
                <Phone className="h-4 w-4" />
                {site.contactPhone}
              </a>
            )}
            {whatsapp && (
              <a
                href={`https://wa.me/${whatsapp}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-card px-4 text-base font-semibold hover:bg-secondary"
              >
                <MessageCircle className="h-4 w-4" />
                WhatsApp
              </a>
            )}
            <ChannelLink className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-card px-4 text-base font-semibold hover:bg-secondary">
              <MessageCircle className="h-4 w-4" aria-hidden="true" />
              {tf("channel")}
            </ChannelLink>
          </div>
        </section>
      )}
      <SiteInvite />
    </article>
  );
}
