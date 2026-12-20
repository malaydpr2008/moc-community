import { redirect } from "@/i18n/routing";

/**
 * Spec 022 US5 / T048: retires the 1,710-line legacy /work/festivals page in favor of
 * the unified 4-tab Event Manager at /work/events/[slug].
 */
export default async function WorkFestivalsRedirect({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ event?: string }>;
}) {
  const { locale } = await params;
  const { event } = await searchParams;
  redirect({
    href: event ? `/work/events/${encodeURIComponent(event)}` : "/work/events",
    locale,
  });
}
