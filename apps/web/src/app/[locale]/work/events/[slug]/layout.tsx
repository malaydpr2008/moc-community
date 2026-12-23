import { Suspense, type ReactNode } from "react";

import { EventDeskFrame } from "@/components/domain/event-desk/frame";

/** Spec 039: the menu of one event stands around all its pages in the workspace. */
export default function WorkEventLayout({ children }: { children: ReactNode }) {
  return (
    <Suspense fallback={null}>
      <EventDeskFrame>{children}</EventDeskFrame>
    </Suspense>
  );
}
