import { redirect } from "@/i18n/routing";

/** An address from before ADR 0002 that staff may still have saved. */
export default async function OldPageRedirect({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { locale, slug } = await params;
  redirect({ href: `/work/events/${slug}/paperwork`, locale });
}
