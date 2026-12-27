# 0029: The website and the organization of an event are two things

**Status**: Accepted 2026-12-27 (owner). Details: [decision log](../14-decision-log.md), 2026-12-27, 32 to 48.

**Changes**: [spec 015](../../specs/015-community-site-layout/spec.md) FR-008 and
[spec 032](../../specs/032-registration-payment-readiness/spec.md) FR-016.

## Context

The site was made for one community. Its name, its logo and the head of its papers were the same thing. On 27 December 2026 the owner asked:
"replace panch bhattmewara samaj with "Jay Ekling Nath" and we put picture of maharana pratap instead. I want to keep name on panch bhattmewara
limited to event and the headers we print for our paper for perticular event will use this organization or company name".

An event had the name of its organizer since spec 032, but no picture. Its papers took the logo of the site, some papers had no head at all, and
the browser printed the name of the site above every sheet. With a new name and logo in the settings, the papers of the community would have
shown the picture of the website beside the name of the community.

## Decision

1. **The website has a name, a short name, a logo and a wide picture of its own.** They are in the site settings, and only a site admin changes
   them. They stand in the bar at the top, in the footer, on the About page, in the installed app and in links to the site.
2. **An event belongs to an organization, with a name in two languages and a logo.** Both are kept with the event, and a site admin puts them in.
   They stand above the title of the event and at the top of every paper of the event. Links to the event and the line that the browser prints
   above each sheet say the name.
3. **The two are never mixed.** An organization without a logo shows its name alone. Only an event that names nobody shows the name and the
   logo of the website.
4. **The icon of the app belongs to the website, and it is a file of the site.** Phones want it in fixed sizes, and they keep it as long as its
   address stays the same. So another icon needs an update of the site, and new file names.

## Consequences

- Another community can hold its event on the same site, with its own name on its own papers, without a change of the code.
- A new paper begins with `DocumentHeader`, or with `SheetHead` when its head has more lines, and the address of its event. It never reads the
  settings of the site for its head.
- The update copies the logo that the site has on that day to every event that names an organization. So the papers keep their picture.
- The sign-in page of the main site has a copy of the site's name of its own. After a new name it needs one command
  ([operations](../08-ops-and-deployment.md), section 4).
- Older specs and the title of the constitution keep the name they were written with.

## Alternatives considered

- **Change only the name in the site settings.** No work, but the community's own event would show its name only in its last line, and its papers
  another picture.
- **A list of organizations, and each event chooses one.** Right when several of them hold many events. For one event it is only more to fill in.
  The three fields can move there later.
- **Let the site settings change the icon of the app too.** Any picture could then become the icon, also one that phones cut or that nobody can
  recognize at that size.
