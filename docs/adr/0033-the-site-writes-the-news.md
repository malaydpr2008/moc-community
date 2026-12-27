# 0033: The site writes the news, and a person sends it

**Status**: Accepted 2026-12-28. The owner asked on 2026-12-27 that journalists type no links and have less work. This record says how it is done.
Details: [spec 080](../../specs/080-professional-news/spec.md).

**Changes**: FR-012 of [spec 013](../../specs/013-news-feed-and-sharing/spec.md), which wanted drafts in the database.

## Context

A result holds nearly everything a story needs: who won, what, against whom, with which score. Until now a journalist chose a ready line and typed the rest. News had
often no headline, was in one language, and nobody saw the score or got from the story to the match. The people who help are often young, use a phone, and stand at a
court.

## Decision

1. **A story knows what it is about**: a match, winners, a performance, a participant, a game or a day. Names, score and links come from that. Nobody types a
   link.
2. **The site writes headline and text itself, in English and Hindi, with fixed sentences.** A person can change every word. No outside service sees names or
   results.
3. **Ready stories are not saved.** They are made when somebody opens "Write news", with the results of that moment.
4. **A person always sends.** Nothing is posted by the site alone.
5. **What a reader has seen does not change by itself.** The words follow a corrected result only until the story is posted. Then the media team gets a warning. The
   facts under the text always are those of now.

## Consequences

- A final becomes a story in both languages with a few taps, with or without a photo.
- Two stories about two finals sound alike. The ready lines change from story to story, and a person can write more.
- A new kind of game or of news needs its sentences in both languages in `events/services/news_words.py`, by somebody who knows both.
- The site knows nothing about a nice moment. Such a story needs a photo or words of a person.

## Alternatives considered

- **Drafts in the database after each result.** On a day with 150 matches most of them would never be used. Each would have to follow every correction, and
  somebody would have to clean up.
- **An AI service writes.** Livelier words, but it can get a name or a score wrong, it would see the names of members, and it needs the internet and a contract.
- **Posting by itself.** No work at all, but a wrong tap of a scorer would be news a moment later.
