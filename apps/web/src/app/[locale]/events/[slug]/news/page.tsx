import type { FestivalList, NewsPage } from "@moc-community/api-client";
import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { NewsList } from "@/components/domain/news/news-list";
import { WriteNews } from "@/components/domain/news/write-news";
import { ChannelLine } from "@/components/domain/site/whatsapp";
import { PAGE_TITLE } from "@/components/domain/site/plain-list";
import { newsListPath } from "@/lib/events/news-api";
import { buildFestivalMetadata } from "@/lib/seo/metadata";
import { fetchPublicJson } from "@/lib/site/server";

export const revalidate = 15;

type Props = { params: Promise<{ locale: string; slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { locale, slug } = await params;
  const t = await getTranslations({ locale, namespace: "news" });
  return buildFestivalMetadata(locale, slug, { path: "news", title: t("title") });
}

export default async function EventNewsPage({ params }: Props) {
  const { slug } = await params;
  const t = await getTranslations("news");
  const [first, festival] = await Promise.all([
    fetchPublicJson<NewsPage>(newsListPath(slug), 15),
    // The layout of the event has asked for it already.
    fetchPublicJson<FestivalList>(`/api/v1/festivals/${encodeURIComponent(slug)}/`, 30),
  ]);
  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between gap-3">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        <WriteNews slug={slug} festivalId={festival?.id ?? ""} />
      </div>
      <NewsList slug={slug} first={first} />
      <ChannelLine text="news" />
    </div>
  );
}
