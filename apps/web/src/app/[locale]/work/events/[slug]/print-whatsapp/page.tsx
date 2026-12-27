import { WhatsAppPoster } from "@/components/domain/site/whatsapp-poster";

export default async function PrintWhatsAppPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <WhatsAppPoster slug={slug} />;
}
