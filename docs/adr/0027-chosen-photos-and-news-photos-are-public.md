# 0027: Photos that admins and journalists choose are public, news photos too

**Status**: Accepted 2026-12-25 (owner). Built 2026-12-25. Details: [spec 075](../../specs/075-coverage-on-the-front-page/spec.md).

**Changes**: the rule of the constitution that photos of news are for members unless an admin opens them. Adds to [0026](0026-photos-of-participants-are-public.md):
some photos of participants now stand on the front page.

## Context

Most viewers look at the event on a phone and are not signed in. The owner wants the site to bring the event to them: "our viewers should not
struggle to view content. we should serve them content indeed." On event days the front page therefore begins with scores, photos and results.
A photo that any signed-in person adds to a participant was public at once, but the news photo of a chosen journalist was not.

Asked whether to build it "with the photos chosen by admins and journalists open to everybody", the owner answered "yes build".

## Decision

1. **What an admin or a journalist adds to a participant stands on the front page at once.**
2. **From the photos of all others they choose with a tap.** Nobody has to do it: what nobody taps stays on the page of the participant.
3. **The photo of new news is for everybody**, unless the writer, or later an admin, says that only members see it. News from before
   stays as it was.
4. **"Report" stays, also on the front page.** The first report hides the photo everywhere until an admin decides.
5. **A public photo may stay in a browser for one minute**, those of news like those of participants. No server in between keeps a copy.

## Consequences

- The photo of a journalist is seen by everybody before a second person has looked at it. The page tells the writer to ask the people in it first.
- Anybody can take a photo off the front page by reporting it. An admin brings it back with one tap.
- Whoever has saved or passed on a public photo keeps it, also after it is deleted here.
- The same is true for the preview that WhatsApp makes of a link. It shows the photo of a participant only if an admin or a journalist took or chose it
  (added 2026-12-26 with step 2 of spec 075).
- All photos come over the internet line of the home server. Lists load small copies only, each when it comes near the screen.

## Alternatives considered

- **Every photo on the front page at once.** Nothing to do for anybody, but any signed-in person could then decide what the whole community sees first.
- **An admin approves each photo.** Safer, but nobody has time for it on the day.
- **Photos for members only.** Most viewers would open an empty page.
