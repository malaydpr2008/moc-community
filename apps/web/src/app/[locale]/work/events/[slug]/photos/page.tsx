import { PhotoDeskPage } from "@/components/domain/photos/photo-desk";

export default async function EventPhotoDeskPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <PhotoDeskPage slug={slug} />;
}
