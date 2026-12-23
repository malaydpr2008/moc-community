"use client";

import { useParams } from "next/navigation";
import { Suspense } from "react";

import { SignupForm } from "@/components/domain/events/signup/signup-form";
import { LoadingBox } from "@/components/ui/loading-box";

export default function EventPublicRegisterPage() {
  const params = useParams<{ slug: string }>();
  return (
    <Suspense
      fallback={<LoadingBox className="h-64 rounded-xl border border-border bg-card" />}
    >
      <SignupForm slug={String(params?.slug ?? "")} />
    </Suspense>
  );
}
