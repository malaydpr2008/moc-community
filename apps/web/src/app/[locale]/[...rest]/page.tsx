import { notFound } from "next/navigation";

/** Any address without a page: shows not-found.tsx inside the normal header, in the reader's language. */
export default function NoSuchPage() {
  notFound();
}
