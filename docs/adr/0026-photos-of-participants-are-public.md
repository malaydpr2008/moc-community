# 0026: Photos of participants are public, and people add them freely

**Status**: Accepted 2026-12-24 (owner). Built 2026-12-24. Details: [spec 064](../../specs/064-photos-of-participants/spec.md).

**Changes**: the rule of the constitution that photos are for members unless an admin opens them, only for these photos.

## Context

The owner wants to bring people to the event on the site: "people can open and watch publically without login anytime", and "let them click
photos freely". Many participants of drawing, singing or dance are children, and nobody has time to look at each photo on the day.

## Decision

1. **Everybody can see** the photos of participants of stage programmes, without signing in.
2. **Whoever is signed in can add them**, without an approval and without a volunteer job. Admins see who added a photo; visitors do not.
3. **A new photo is shown at once. The first report hides it** until an admin decides. After an admin has allowed it, a new report only asks.
4. **The participant, a linked parent, whoever added it and admins can delete a photo.** The file is deleted too.
5. **An admin can stop** adding for the event or a programme, all photos of one participant, or one person with all their photos.
6. **One QR code for the whole event** opens a page where people choose the participant. The code gives no right.

## Consequences

- A bad photo can be seen until somebody reports it.
- Somebody can hide good photos by reporting them. An admin brings each back with one tap, and it then stays.
- Whoever has saved or passed on a public photo keeps it, also after it is deleted here. A copy used in news has to be taken down there.
- Photos need space on the disk of the home server, and its internet connection sends them. Lists load small copies only.

## Alternatives considered

- **An admin looks at each photo first.** Safer, but nobody has time for it on the day.
- **Volunteers as photographers, who ask to cover a person.** Our first draft; the owner wanted people to take photos freely.
- **A card with a QR code for each participant.** Decided first, and replaced by the owner the same day: too many cards to manage.
