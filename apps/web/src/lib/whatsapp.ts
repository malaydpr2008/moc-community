/** Spec 053: the two WhatsApp links. The server checks them again (`apps/api/core/whatsapp.py`). */

export type LinkKind = "channel" | "group";

const CODE = /^[A-Za-z0-9_-]{10,60}$/;

function read(raw: string): { kind: LinkKind; link: string } | null {
  const text = raw.trim();
  let url: URL;
  try {
    url = new URL(text.includes("://") ? text : `https://${text}`);
  } catch {
    return null;
  }
  if (url.protocol !== "https:" || url.port || url.username || url.password) return null;
  const path = url.pathname.replace(/^\/+|\/+$/g, "").split("/");
  if (url.hostname === "whatsapp.com" || url.hostname === "www.whatsapp.com") {
    return path.length === 2 && path[0] === "channel" && CODE.test(path[1])
      ? { kind: "channel", link: `https://whatsapp.com/channel/${path[1]}` }
      : null;
  }
  if (url.hostname !== "chat.whatsapp.com") return null;
  const code = path.length === 2 && path[0] === "invite" ? path[1] : path.length === 1 ? path[0] : "";
  return CODE.test(code) ? { kind: "group", link: `https://chat.whatsapp.com/${code}` } : null;
}

/** The clean link, or why it cannot be saved here: the other kind of link, or no such link at all. */
export function checkLink(kind: LinkKind, raw: string): { link: string; problem: null | "other" | "wrong" } {
  if (!raw.trim()) return { link: "", problem: null };
  const found = read(raw);
  if (!found) return { link: "", problem: "wrong" };
  return found.kind === kind ? { link: found.link, problem: null } : { link: "", problem: "other" };
}
