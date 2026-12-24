import { redirect } from "@/i18n/routing";

/** An address from before spec 060, still in alerts on phones and in saved links. */
export default async function OldPageRedirect({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { locale, slug } = await params;
  redirect({ href: `/work/events/${slug}/roles`, locale });
}
