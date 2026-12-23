import { redirect } from "@/i18n/routing";

/** Spec 022 C2: legacy /setup wizard redirects cleanly into Event Manager Details tab. */
export default async function EventSetupRedirect({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { locale, slug } = await params;
  redirect({ href: `/work/events/${slug}?tab=settings`, locale });
}
