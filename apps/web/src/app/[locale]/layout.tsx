import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { notFound } from "next/navigation";
import { NextIntlClientProvider } from "next-intl";
import { getMessages } from "next-intl/server";

import { routing } from "@/i18n/routing";
import { ThemeProvider } from "@/components/domain/theme-provider";
import { AuthProvider } from "@/components/domain/auth-provider";
import { SyncProvider } from "@/components/domain/sync-provider";
import { AppShell } from "@/components/domain/app-shell";
import { SiteProvider } from "@/components/domain/site-provider";
import { getBrand } from "@/lib/seo/metadata";
import { getCurrentEvent, getSite, SITE_URL } from "@/lib/site/server";
import "../globals.css";

// Spec 009: the fonts live in the repo (src/fonts, SIL Open Font License), so a build never downloads them.
const inter = localFont({
  src: "../../fonts/inter-latin-wght-normal.woff2",
  weight: "100 900",
  variable: "--font-inter",
  display: "swap",
});

const jakarta = localFont({
  src: "../../fonts/plus-jakarta-sans-latin-wght-normal.woff2",
  weight: "200 800",
  variable: "--font-jakarta",
  display: "swap",
});

const devanagari = localFont({
  src: "../../fonts/noto-sans-devanagari-devanagari-wght-normal.woff2",
  weight: "100 900",
  variable: "--font-devanagari",
  display: "swap",
});

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const brand = await getBrand(locale);
  const images = brand.ogImage
    ? [{ url: brand.ogImage, alt: brand.siteName }]
    : [{ url: "/og-default.png", width: 1200, height: 630, alt: brand.siteName }];

  return {
    metadataBase: new URL(SITE_URL),
    title: {
      default: brand.siteName,
      template: `%s | ${brand.siteName}`,
    },
    description: brand.defaultDescription,
    manifest: "/manifest.webmanifest",
    appleWebApp: {
      capable: true,
      statusBarStyle: "default",
      title: brand.site.shortName || brand.siteName,
    },
    openGraph: {
      type: "website",
      siteName: brand.siteName,
      locale: brand.ogLocale,
      title: brand.siteName,
      description: brand.defaultDescription,
      images,
    },
    twitter: {
      card: "summary_large_image",
      title: brand.siteName,
      description: brand.defaultDescription,
      images: images.map((i) => i.url),
    },
  };
}

export const viewport: Viewport = {
  themeColor: "#EA580C",
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default async function LocaleLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;

  if (!routing.locales.includes(locale as "en" | "hi")) {
    notFound();
  }

  const [messages, site, current] = await Promise.all([getMessages(), getSite(), getCurrentEvent()]);

  return (
    <html
      lang={locale}
      suppressHydrationWarning
      className={`${inter.variable} ${jakarta.variable} ${devanagari.variable}`}
    >
      <body className={locale === "hi" ? "leading-relaxed antialiased" : "antialiased"}>
        <ThemeProvider>
          <NextIntlClientProvider messages={messages}>
            <SiteProvider site={site} current={current}>
              <AuthProvider>
                <SyncProvider>
                  <AppShell>{children}</AppShell>
                </SyncProvider>
              </AuthProvider>
            </SiteProvider>
          </NextIntlClientProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
