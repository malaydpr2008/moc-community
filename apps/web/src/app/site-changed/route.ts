import { revalidateTag } from "next/cache";

import { isSiteAdmin, SITE_TAG } from "@/lib/site/server";

/** After a site admin changed the settings of the site: the next visitor gets new pages, not the kept ones (spec 075). */
export async function POST(request: Request): Promise<Response> {
  if (!(await isSiteAdmin(request.headers.get("cookie")))) return new Response(null, { status: 403 });
  revalidateTag(SITE_TAG);
  return new Response(null, { status: 204 });
}
