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

const SITE_URL =
  process.env.NEXT_PUBLIC_SITE_URL?.replace(/\/+$/, "") ||
  "https://community.malayonlineclasses.in";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const isHindi = locale === "hi";
  const siteName = isHindi ? "पंच भट्टमेवाड़ा समाज" : "Panch Bhattmewara Samaj";
  const description = isHindi
    ? "पंच भट्टमेवाड़ा समाज — खेल एवं सांस्कृतिक उत्सव, ब्रैकेट, स्कोरिंग और परिणाम (ऑफ़लाइन सपोर्ट सहित)।"
    : "Panch Bhattmewara Samaj — Offline-first sports & cultural portal for festivals, brackets, match scoring, and judge rubrics.";

  return {
    metadataBase: new URL(SITE_URL),
    title: {
      default: siteName,
      template: `%s | ${siteName}`,
    },
    description,
    manifest: "/manifest.webmanifest",
    appleWebApp: {
      capable: true,
      statusBarStyle: "default",
      title: siteName,
    },
    openGraph: {
      type: "website",
      siteName,
      locale: isHindi ? "hi_IN" : "en_IN",
      title: siteName,
      description,
      images: [
        {
          url: "/og-default.png",
          width: 1200,
          height: 630,
          alt: siteName,
        },
      ],
    },
    twitter: {
      card: "summary_large_image",
      title: siteName,
      description,
      images: ["/og-default.png"],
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

  const messages = await getMessages();

  return (
    <html
      lang={locale}
      suppressHydrationWarning
      className={`${inter.variable} ${jakarta.variable} ${devanagari.variable}`}
    >
      <body className={locale === "hi" ? "leading-relaxed antialiased" : "antialiased"}>
        <ThemeProvider>
          <NextIntlClientProvider messages={messages}>
            <AuthProvider>
              <SyncProvider>
                <AppShell>{children}</AppShell>
              </SyncProvider>
            </AuthProvider>
          </NextIntlClientProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
