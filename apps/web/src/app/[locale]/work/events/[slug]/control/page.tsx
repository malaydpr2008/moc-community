import { ControlPage } from "@/components/domain/control/control-page";

export default async function EventControlPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <ControlPage slug={slug} />;
}
