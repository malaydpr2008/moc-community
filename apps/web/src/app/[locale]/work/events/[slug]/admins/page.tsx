import { AdminsPage } from "@/components/domain/control/admins-page";

export default async function EventAdminsPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <AdminsPage slug={slug} />;
}
