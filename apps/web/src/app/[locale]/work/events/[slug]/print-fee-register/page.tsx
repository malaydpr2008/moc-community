import { ReceiptsGone } from "@/components/domain/events/receipts-gone";

export default async function OldPaymentListPage({ params }: { params: Promise<{ slug: string }> }) {
  return <ReceiptsGone staffSlug={(await params).slug} />;
}
