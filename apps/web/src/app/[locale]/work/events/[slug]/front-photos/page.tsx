import { FrontPhotosPage } from "@/components/domain/coverage/front-photos";

export default async function EventFrontPhotosPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <FrontPhotosPage slug={slug} />;
}
