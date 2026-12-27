import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { BracketPage } from "@/components/domain/bracket/bracket-page";
import type { LocalMatchRecord } from "@/lib/offline/db";
import { loadBracket } from "@/lib/bracket-data";
import { buildPageMetadata } from "@/lib/seo/metadata";
import { absoluteUrl } from "@/lib/site/server";

type Params = Promise<{ locale: string; slug: string; categoryId: string }>;

export async function generateMetadata({
  params,
}: {
  params: Params;
}): Promise<Metadata> {
  const { locale, slug, categoryId } = await params;
  const data = await loadBracket(locale, slug, categoryId);
  const path = `/events/${slug}/bracket/${categoryId}`;
  if (!data)
    return buildPageMetadata({
      locale,
      path,
      title: locale === "hi" ? "ड्रॉ" : "Bracket",
    });
  const title = `${data.gameName} — ${data.groupName} · ${data.eventTitle}`;
  const text = locale === "hi" ? `${data.eventTitle} का ड्रॉ` : `The bracket at ${data.eventTitle}`;
  // The picture made next to this page (opengraph-image.tsx).
  const picture = absoluteUrl(`${path}/opengraph-image`) ?? "";
  return buildPageMetadata({ locale, path, title, shared: { page: title, title, text, picture } });
}

/** Spec 012 US5: one group's bracket to show, share and print. */
export default async function BracketRoute({
  params,
  searchParams,
}: {
  params: Params;
  searchParams: Promise<{ print?: string }>;
}) {
  const { locale, slug, categoryId } = await params;
  const { print } = await searchParams;
  const data = await loadBracket(locale, slug, categoryId);
  if (!data) notFound();
  return (
    <BracketPage
      slug={slug}
      moduleSlug={data.moduleSlug}
      categoryId={categoryId}
      eventTitle={data.eventTitle}
      gameName={data.gameName}
      groupName={data.groupName}
      format={data.category.format ?? "MANUAL"}
      matches={(data.category.matches ?? []) as unknown as LocalMatchRecord[]}
      groups={data.category.group_standings ?? []}
      print={print === "1"}
    />
  );
}
