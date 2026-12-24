import { RolesPage } from "@/components/domain/roles/roles-page";

export default async function EventRolesPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <RolesPage slug={slug} />;
}
