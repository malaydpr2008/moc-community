import type { NewsPost } from "@moc-community/api-client";
import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { NewsRead } from "@/components/domain/news/news-read";
import { headline } from "@/lib/events/news";
import { newsPhotoPath, newsPostPath } from "@/lib/events/news-api";
import { buildFestivalMetadata, buildPageMetadata } from "@/lib/seo/metadata";
import { absoluteUrl, fetchPublicJson } from "@/lib/site/server";

export const revalidate = 15;

type Props = { params: Promise<{ locale: string; slug: string; id: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { locale, slug, id } = await params;
  const post = await fetchPublicJson<NewsPost>(newsPostPath(id), 15);
  if (!post) {
    const t = await getTranslations({ locale, namespace: "news" });
    return buildFestivalMetadata(locale, slug, { path: `news/${id}`, title: t("title") });
  }
  const { title, small } = headline(post, locale);
  return buildPageMetadata({
    locale,
    path: `/events/${slug}/news/${id}`,
    title,
    description: post.body || small || undefined,
    // The preview in WhatsApp is seen by everybody, so only a photo that everybody may see.
    image: post.photo === "EVERYONE" ? absoluteUrl(newsPhotoPath(id)) : undefined,
  });
}

export default async function NewsPostPage({ params }: Props) {
  const { slug, id } = await params;
  const first = await fetchPublicJson<NewsPost>(newsPostPath(id), 15);
  return <NewsRead slug={slug} id={id} first={first} />;
}
