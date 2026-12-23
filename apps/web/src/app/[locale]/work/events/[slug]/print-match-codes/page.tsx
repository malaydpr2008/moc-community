import { MatchCodesPrint } from "@/components/domain/control/match-codes-print";

export default async function PrintMatchCodesPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <MatchCodesPrint slug={slug} />;
}
