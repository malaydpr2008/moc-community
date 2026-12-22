"use client";

import { useParams } from "next/navigation";

import { PaperworkPackHub } from "@/components/domain/events/paperwork/paperwork-pack-hub";

export default function FestivalPaperworkPackPage() {
  const params = useParams<{ slug: string }>();
  const slug = String(params?.slug ?? "");

  return <PaperworkPackHub slug={slug} />;
}
