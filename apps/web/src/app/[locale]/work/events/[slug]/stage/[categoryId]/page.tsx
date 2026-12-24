import { StagePage } from "@/components/domain/control/stage-page";

export default async function EventStagePage({ params }: { params: Promise<{ slug: string; categoryId: string }> }) {
  const { slug, categoryId } = await params;
  return <StagePage key={categoryId} slug={slug} categoryId={categoryId} />;
}
