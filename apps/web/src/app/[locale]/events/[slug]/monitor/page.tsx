import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { MonitorPage } from "@/components/domain/event-site/monitor-page";
import { buildFestivalMetadata } from "@/lib/seo/metadata";

export async function generateMetadata({ params }: { params: Promise<{ locale: string; slug: string }> }): Promise<Metadata> {
  const { locale, slug } = await params;
  const t = await getTranslations({ locale, namespace: "monitor" });
  return buildFestivalMetadata(locale, slug, { path: "monitor", title: t("title") });
}

export default async function EventMonitorPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <MonitorPage slug={slug} />;
}
