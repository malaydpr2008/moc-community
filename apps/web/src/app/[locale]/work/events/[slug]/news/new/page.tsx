import { NewsWriter } from "@/components/domain/news/news-writer";

export default async function NewNewsPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <NewsWriter slug={slug} />;
}
