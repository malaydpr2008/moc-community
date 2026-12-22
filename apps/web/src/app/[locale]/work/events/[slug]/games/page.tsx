import { GamesSetup } from "@/components/domain/events/games-setup";

export default async function GamesSetupPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <GamesSetup slug={slug} />;
}
