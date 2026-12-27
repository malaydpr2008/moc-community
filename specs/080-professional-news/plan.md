# Plan: 080 News that looks professional

For whoever checks, repairs or extends it. The [spec](spec.md) says what it does and why, [0033](../../docs/adr/0033-the-site-writes-the-news.md) why the site
writes the words itself. What is not here is as in the [plan of 013](../013-news-feed-and-sharing/plan.md).

## The way of a story

```text
events/services/
  news_ideas.py    what news can be about, with the story written already. Search. The way in from a match, winners or a photo
  news_words.py    headline and text in both languages; the names and the score for the ready lines; what happened on a day
  news.py          sending, deciding, correcting, keeping on top; the list; the page of the media team
  news_photos.py   the first photo and up to four more; their files
  news_facts.py    what stands under the text, as it is when somebody reads
  coverage.py      the front page: winners in the card of the story about them
  link_cards.py    the card of a link
```

`views_news.py` and `serializers_news.py` are the API. The web has `components/domain/news/`, its logic is in `lib/events/news.ts`, the calls in `news-api.ts`.

| File | What |
|---|---|
| `news-writer.tsx` | "Write news". `choose-story.tsx` is step 1, `choose-photos.tsx` step 2, `word-fields.tsx` step 3 |
| `news-desk.tsx` | The page of the media team. `desk-story.tsx` is one story, `story-change.tsx` its words and photos |
| `news-read.tsx`, `story-facts.tsx` | One story, and the facts under it |
| `news-list.tsx`, `news-row.tsx`, `home-news.tsx` | The list, one row of it, the front page |
| `write-news.tsx` | The black button on News, on the page of a match and of winners, and for journalists on the front page |

## Data (events/0064 and 0065)

- `NewsPost` knows what it is about: `match`, `category`, `performance`, `entry`, `module` or `day`. At most one is set, and `ABOUT` in `news.py` says which fits a kind.
- `heading_hi` and `body_hi` are the Hindi words. Stories from before have none, and are read as they were.
- `site_words` names the fields that the site wrote. Only these follow the result.
- `told_result` is what the words rest on: winner and score. When it is another one now, the page of the media team warns.
- `caption`, `caption_hi`, `pinned_until`, `corrected_at`. `NewsPhoto` holds the photos after the first one, with a file and a small copy each.
- 0065 adds the first ready lines for "Coming up" and "The day in short", and changes "Well played" into "Well done" where nobody has changed it.

## Addresses

| Address | What |
|---|---|
| `GET /festivals/<slug>/news/write/?match=&group=&photo=` | Ready stories, ready lines, and which story to begin with |
| `GET /festivals/<slug>/news/write/people/?q=` | Participants by name or village |
| `GET, POST /festivals/<slug>/news/` | The list (`page`, `kind`, `game`); sending |
| `GET /festivals/<slug>/news/desk/` | The page of the media team |
| `GET, PATCH /news/<id>/` | One story with its facts; correcting. `result`: `WRITE` lets the site write it again, `KEEP` says that the words are right |
| `POST /news/<id>/decide/`, `/pin/` | Post, refuse, take down, show again; keep on top |
| `GET, POST, DELETE /news/<id>/photo/` | The first photo |
| `POST /news/<id>/photos/`; `GET, PATCH, DELETE /news/<id>/photos/<photo>/` | The others |

## Who may do what

| | Site admin, event admin | Trusted journalist | Journalist |
|---|---|---|---|
| Send | Is there at once | Is there at once | Waits |
| Correct, change photos, take back or take down | Every story | Their own | Their own, while it waits |
| Show again | Every story | Their own, unless an admin took it down | No |
| Keep on top | Yes | No | No |

`Rights` in `news.py` decides this for the API, and the answer for each story says what its reader may do (`may_change`, `may_decide`).

## Decisions that are easy to break

- **Ready stories are never saved.** They are made when the page opens. A draft in the database would have an old result after a correction, and
  somebody would have to throw away the rest.
- **`site_words` decides who owns a word.** A field in it is written again when the story is shown on the page of the media team and when it is posted. As soon
  as a person changes the field, it leaves the list. Whoever adds a field with words adds it to `FIELDS`.
- **After posting nothing changes by itself.** Readers have seen the words. The facts under them are always those of now.
- **No time in the words of "Coming up".** A plan moves. The time is among the facts, on the list and in the card of the link.
- **The words fit one person, a pair and a team, a woman and a man.** So there is no English verb that changes with the number and no Hindi verb
  that changes with the person: "The title goes to …", "… के नाम". They never say "today". `test_the_words_never_say_today_or_a_verb_that_does_not_fit` holds this.
- **A nice moment needs a person.** "A moment from Songs" alone is empty: `has_words` counts the words of the site only for the other kinds. A notice gets no
  ready line by itself.
- **One language is enough.** A missing one is a reminder. Readers get the other one.
- **A photo has a key in its address** (`photo_key`), made from its file. Another photo has another address, so nobody sees the old one from the memory
  of the browser. The file goes with the change, not before it is saved (`drop_later`).
- **Several photos are sent one after the other**, the first one with the story. When one does not arrive, the story is there, and the page offers to send
  the rest. Each has an id from the phone, so sending again makes no second one.
- **On the front page the winners stand once.** The first story about a group or its final has the list of its winners, and the card of the winners is left out
  (`_with_winners`). When the story is taken down, the card is back. The story on top is outside of the list and changes nothing there.
- **The names of the day** come from `day_name`: "Day 2", or the date for games before or after the event.
- **No question to the database for each story or group.** `Known` reads the places of many groups together. `test_more_news_asks…` counts.

## Tests

| File | What it holds |
|---|---|
| `test_news_stories.py` | Ready stories, words in both languages, words that follow, facts, a changed result, on top, the list by game, private details |
| `test_news_photos.py` | Several photos, another photo, files that are deleted, who may see and change them |
| `test_news.py` | Sending, deciding, rights, ready lines, as before |
| `test_coverage.py`, `test_link_cards.py` | Winners in the story, the story on top, the card of a link |
| `news.test.ts`, `coverage.test.ts`, `share-card.test.ts` | Words before sending, Hindi in its place, headline, days, the list on the front page |

## Speed

Tried on 2026-12-28 with a made-up event of 110 groups, 464 entries, 300 matches and 88 stories: ready stories 0.4 seconds, the page of the media team 0.3, the list and
one story under 0.05, the front page 0.2.
