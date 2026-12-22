import { StaffInvoices } from "@/components/domain/events/staff-invoices";

export default async function StaffInvoicesPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <StaffInvoices slug={slug} />;
}
