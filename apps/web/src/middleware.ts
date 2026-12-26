import createMiddleware from "next-intl/middleware";
import { routing } from "./i18n/routing";

export default createMiddleware(routing);

export const config = {
  matcher: ["/((?!api|admin|accounts|site-changed|_next|_vercel|manifest\\.webmanifest|sw\\.js|.*\\..*).*)"],
};
