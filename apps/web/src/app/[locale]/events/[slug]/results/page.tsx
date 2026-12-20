import { redirect } from "@/i18n/routing";

/** Spec 022 FR-008: legacy /results sub-page redirects cleanly to the simplified event page. */
export default async function EventResultsRedirect({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { locale, slug } = await params;
  redirect({ href: `/events/${slug}`, locale });
}
