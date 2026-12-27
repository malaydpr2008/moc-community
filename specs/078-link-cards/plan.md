# Plan: 078 A card of its own for every link

| Part | Where |
|---|---|
| What the API gives: photo and place of a link, participant, programme | `apps/api/events/services/link_cards.py` |
| What each card says (pure, tested) | `apps/web/src/lib/events/share-card.ts` |
| Where everything stands (pure, tested) | `apps/web/src/lib/events/card-layout.ts` |
| The drawing, with sharp | `apps/web/src/lib/site/card-picture.ts` |
| Loading, the address of a picture | `apps/web/src/lib/site/share-card.ts` |
| The pictures | `/cards/<language>/<event>/<kind>/<id>.jpg` and `/cards/site.jpg` |
| Fonts, with their licences | `apps/web/public/og-fonts` |

- To add a kind: its words in `share-card.ts`, its name in `CARD_KINDS`, and `buildCardMetadata` in the head of its page.
- No table and no migration. New addresses in the API: `people/<number>/card/` and `modules/<slug>/card/` of an event.
- New in production: `INTERNAL_MEDIA_BASE_URL` in `infra/docker/compose.prod.yml`. Without it only logos and the picture of the event are missing.
- A new font must be a plain TTF file, and `KNOWN` in `card-layout.ts` names the letters it has.
