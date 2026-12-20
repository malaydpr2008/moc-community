"use client";

import { EventHelper } from "@/components/domain/events/event-helper";

/** Spec 011 Part D: step 1 of the New event helper (the event is saved as a draft on Next). */
export default function NewEventPage() {
  return <EventHelper slug={null} step={1} />;
}
