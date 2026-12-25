import { createNavigation } from "next-intl/navigation";
import { defineRouting } from "next-intl/routing";
import { createElement, type ComponentProps } from "react";

export const routing = defineRouting({
  locales: ["en", "hi"],
  defaultLocale: "en",
  localePrefix: "as-needed",
});

const navigation = createNavigation(routing);
export const { redirect, usePathname, useRouter, getPathname } = navigation;

/**
 * A link that keeps the language. It does not ask for its page ahead: every page here is made anew for each request,
 * so that brings nothing, and the server would be asked for every link on the screen.
 */
export function Link(props: ComponentProps<typeof navigation.Link>) {
  return createElement(navigation.Link, { prefetch: false, ...props });
}
