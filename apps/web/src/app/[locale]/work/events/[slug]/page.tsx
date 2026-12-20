"use client";

import { useParams } from "next/navigation";

import { EventManager } from "@/components/domain/events/event-manager";

/** Spec 022 US5 / FR-011: unified 4-tab Event Manager (Details, Lists, Brackets & Results, Winners). */
export default function WorkEventManagerPage() {
  const params = useParams<{ slug: string }>();
  const slug = String(params?.slug ?? "");
  return <EventManager slug={slug} />;
}
