import { PhotoCodePrint } from "@/components/domain/photos/photo-code-print";

export default async function PrintPhotoCodePage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <PhotoCodePrint slug={slug} />;
}
