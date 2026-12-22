import { redirect } from "@/i18n/routing";

/** An old address: the results are on one page since spec 038. */
export default async function EventResultsRedirect({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { locale, slug } = await params;
  redirect({ href: `/events/${slug}/winners`, locale });
}
