import { redirect } from "@/i18n/routing";

/** Spec 022 FR-008: TV Mode is disabled; redirect cleanly to the simplified event page. */
export default async function EventTvDisabledRedirect({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { locale, slug } = await params;
  redirect({ href: `/events/${slug}`, locale });
}
