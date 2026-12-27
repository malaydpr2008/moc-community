import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { NewsRead } from "@/components/domain/news/news-read";
import { buildCardMetadata } from "@/lib/seo/metadata";
import { eventBelow } from "@/lib/site/event-below";
import { loadNews } from "@/lib/site/share-card";

type Props = { params: Promise<{ locale: string; slug: string; id: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { locale, slug, id } = await params;
  const t = await getTranslations({ locale, namespace: "news" });
  return buildCardMetadata(locale, slug, "news", id, t("title"));
}

export default async function NewsPostPage({ params }: Props) {
  const { slug, id } = await params;
  const [first, below] = await Promise.all([loadNews(id), eventBelow(slug)]);
  return <NewsRead key={id} slug={slug} id={id} first={first} below={below} />;
}
