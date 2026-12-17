import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Panch Bhattmewara Samaj",
    short_name: "PB Samaj",
    description: "Offline-first sports & cultural portal for Panch Bhattmewara Samaj (English & Hindi).",
    start_url: "/",
    display: "standalone",
    background_color: "#FAFAF9",
    theme_color: "#EA580C",
    icons: [
      {
        src: "/icons/icon-192.png",
        sizes: "192x192",
        type: "image/png",
      },
      {
        src: "/icons/icon-512.png",
        sizes: "512x512",
        type: "image/png",
      },
      {
        src: "/icons/icon-512-maskable.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
    ],
  };
}
