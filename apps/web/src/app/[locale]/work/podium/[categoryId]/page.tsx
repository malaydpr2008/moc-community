import { redirect } from "@/i18n/routing";

/** The podium scorer is gone: places are entered in Control, or under Winners of the game. */
export default async function OldPageRedirect({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  redirect({ href: "/work", locale });
}
