import { NewsDesk } from "@/components/domain/news/news-desk";

export default async function NewsDeskPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <NewsDesk slug={slug} />;
}
