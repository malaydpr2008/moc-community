import { readFile } from "node:fs/promises";
import { join } from "node:path";

import { ImageResponse } from "next/og";

import { bracketRounds } from "@/lib/bracket";
import { loadBracket } from "@/lib/bracket-data";
import { sideName } from "@/lib/draw";
import type { LocalMatchRecord } from "@/lib/offline/db";
import { getSite } from "@/lib/site/server";

export const runtime = "nodejs";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";
export const alt = "Bracket";

async function fonts() {
  const dir = join(process.cwd(), "public", "og-fonts");
  const [bold, regular] = await Promise.all([
    readFile(join(dir, "Inter-Bold.ttf")),
    readFile(join(dir, "Inter-Regular.ttf")),
  ]);
  return [
    {
      name: "Inter",
      data: bold,
      weight: 700 as const,
      style: "normal" as const,
    },
    {
      name: "Inter",
      data: regular,
      weight: 400 as const,
      style: "normal" as const,
    },
  ];
}

// The image renderer cannot shape Devanagari (matras and conjuncts come out wrong), so the picture
// uses English text only; Hindi-only lines are left out. The link's title and description stay in
// the reader's language.
const DEVANAGARI = /[\u0900-\u097F]/;
const latin = (text: string | undefined | null) =>
  text && !DEVANAGARI.test(text) ? text : "";

/** Spec 012 US5: the preview picture for a shared bracket link (event, game, group, the last rounds). */
export default async function Image({
  params,
}: {
  params: Promise<{ locale: string; slug: string; categoryId: string }>;
}) {
  const { slug, categoryId } = await params;
  const [data, site] = await Promise.all([loadBracket("en", slug, categoryId), getSite()]);
  const platformLine = latin(site.platformLineEn);
  const matches = (
    (data?.category.matches ?? []) as unknown as LocalMatchRecord[]
  ).filter((m) => !m.score_payload?.bye);
  const rounds = bracketRounds(matches, "en", (n) => `Round ${n}`).filter(
    (r) => !r.third,
  );
  const shown = rounds.slice(-2);
  const final = rounds.at(-1)?.matches[0];
  const champion =
    final && (final.status === "COMPLETED" || final.status === "WALKOVER")
      ? final.winner_side === "A"
        ? latin(sideName(final.side_a_name, "en"))
        : final.winner_side === "B"
          ? latin(sideName(final.side_b_name, "en"))
          : ""
      : "";
  const heading = [latin(data?.gameName), latin(data?.groupName)]
    .filter(Boolean)
    .join(" — ");

  return new ImageResponse(
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        background: "#fffaf5",
        padding: "48px 56px",
        fontFamily: "Inter",
        color: "#1c1917",
      }}
    >
      <div
        style={{
          display: "flex",
          fontSize: 28,
          color: "#c2410c",
          fontWeight: 700,
        }}
      >
        {latin(data?.eventTitle)}
      </div>
      <div
        style={{ display: "flex", fontSize: 64, fontWeight: 700, marginTop: 8 }}
      >
        {heading || "Bracket"}
      </div>
      {champion ? (
        <div style={{ display: "flex", fontSize: 44, marginTop: 40 }}>
          {`Winner: ${champion}`}
        </div>
      ) : (
        <div style={{ display: "flex", gap: 40, marginTop: 36 }}>
          {shown.map((round) => (
            <div
              key={round.key}
              style={{
                display: "flex",
                flexDirection: "column",
                gap: 12,
                flex: 1,
              }}
            >
              <div
                style={{
                  display: "flex",
                  fontSize: 24,
                  fontWeight: 700,
                  color: "#78716c",
                }}
              >
                {latin(round.label)}
              </div>
              {round.matches.slice(0, 4).map((m) => (
                <div
                  key={m.id}
                  style={{
                    display: "flex",
                    flexDirection: "column",
                    border: "2px solid #e7e5e4",
                    borderRadius: 12,
                    background: "#ffffff",
                    padding: "8px 16px",
                    fontSize: 24,
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      fontWeight: m.winner_side === "A" ? 700 : 400,
                    }}
                  >
                    {latin(sideName(m.side_a_name, "en")) || "—"}
                  </div>
                  <div
                    style={{
                      display: "flex",
                      fontWeight: m.winner_side === "B" ? 700 : 400,
                    }}
                  >
                    {latin(sideName(m.side_b_name, "en")) || "—"}
                  </div>
                </div>
              ))}
            </div>
          ))}
        </div>
      )}
      {platformLine ? (
        <div style={{ display: "flex", marginTop: "auto", fontSize: 24, color: "#57534e" }}>
          {platformLine}
        </div>
      ) : null}
    </div>,
    { ...size, fonts: await fonts() },
  );
}
