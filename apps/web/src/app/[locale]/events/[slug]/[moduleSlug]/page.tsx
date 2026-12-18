import type { Metadata } from "next";

import { buildModuleMetadata } from "@/lib/seo/metadata";
import { ModuleDetailClient } from "./ModuleDetailClient";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string; moduleSlug: string }>;
}): Promise<Metadata> {
  const { locale, slug, moduleSlug } = await params;
  return buildModuleMetadata(locale, slug, moduleSlug);
}

export default function ModuleDetailPage() {
  return <ModuleDetailClient />;
}
