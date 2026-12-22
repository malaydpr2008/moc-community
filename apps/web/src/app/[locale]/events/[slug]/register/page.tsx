"use client";

import { useParams } from "next/navigation";
import { Suspense } from "react";

import { SignupForm } from "@/components/domain/events/signup/signup-form";

export default function EventPublicRegisterPage() {
  const params = useParams<{ slug: string }>();
  return (
    <Suspense
      fallback={<div className="h-64 animate-pulse rounded-xl border border-border bg-card" />}
    >
      <SignupForm slug={String(params?.slug ?? "")} />
    </Suspense>
  );
}
