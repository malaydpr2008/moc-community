"use client";

import { useParams, useSearchParams } from "next/navigation";

import { EventHelper } from "@/components/domain/events/event-helper";
import { clampStep } from "@/lib/event-helper";

/** Spec 011 Part D: the New event helper for a saved draft, at the step in the address. */
export default function EventSetupPage() {
  const params = useParams<{ slug: string }>();
  const search = useSearchParams();
  return <EventHelper slug={String(params?.slug ?? "")} step={clampStep(search.get("step"))} />;
}
