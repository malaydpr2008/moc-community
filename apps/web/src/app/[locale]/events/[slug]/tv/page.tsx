import { redirect } from "@/i18n/routing";

/** The screen for the hall is the full screen of the monitor now (spec 069). Old links still work. */
export default async function TvPage({ params }: { params: Promise<{ locale: string; slug: string }> }) {
  const { locale, slug } = await params;
  redirect({ href: `/events/${slug}/monitor`, locale });
}
