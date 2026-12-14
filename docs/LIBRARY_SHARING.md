# Shared appliance library: design (v2, after independent review)

Goal: every Cozify HAN gets better at recognising appliances because all users together describe them. Users give make, model and type, and receive the combined library back. Dev installs pull from the dev repo, production installs from Cozify's production repo.

Status: steps 1 to 4 are built; the receiver and the production keys are Cozify's part (see the end).

## What is shared, and what is not

Per appliance: brand, model, type, and a small anonymous usage summary: typical power (rounded to 10 W), typical run length (rounded to 5 minutes), and the share of runs in four parts of the day (night, morning, afternoon, evening, in steps of 25 %). Medians over the last 30 days, only when at least 5 runs exist.

Never: appliance names, free text, rooms, timestamps, dates, run lists, readings, serial numbers, entity ids, IP or MAC, Home Assistant details.

The client filters before the preview and before sending (not only on the server): the type is one of the fixed type list or a custom type of letters, digits and spaces (max 30), brand and model max 40 characters, letters, digits and `-_./+ `, no `@`, no `://`, not digits only. Entries failing the filter are not shown and not sent. A test proves that the bytes sent equal the preview.

## One switch

**Shared library** is one switch, **off by default**: whoever joins gives their list and also gets what the others share. Receiving is the reward for giving, so nobody gets the community library without taking part, and nothing leaves the home before the user switches it on, so there is no preselected consent. The card is the first one in Features on the Settings tab, glowing, with the text "Tap to join: give make, model and type, get what others share. You see it first"; a one-time notice (in the user's language) invites the user to join with one tap; the card shows what is given and what is received. Sending starts at once when a receiver exists.

## Pull (library to every home)

- File `community.json` (schema, version date, `models`: brand, model, type, kind, seen bucket, profile) plus `community.json.sig` in the repo under `custom_components/<domain>/nilm/library/`. Source repo is a build-time constant: dev `cozify/han-home-assistant`, production `cozify/han-home-assistant`; `make_production.py` swaps it.
- Integrity: `community.json` is signed with an ed25519 key. The public key ships inside the integration (dev and production have their own key). A file whose signature does not verify is rejected; a plain hash next to the file is not relied on. Both files are requested by the same commit sha, which avoids false mismatches while raw caches differ.
- When: a random delay of 2 to 30 minutes after start, then every 24 h plus a random offset, and once after an installed version change (stored last version). Conditional request, 10 s timeout, body read as a stream and aborted at 1 MB, `async_get_clientsession`, quiet backoff offline, never a repair issue.
- Validation: valid JSON, known schema, kinds only from the fixed list, strings only, same length and character limits as above, at most 20,000 entries, profile power inside the catalogue range of that kind. Otherwise the file is rejected as a whole and the previous copy stays.
- Storage: HA `Store` helper (`.storage`), no blocking file access in the event loop; the model catalogue cache is reset explicitly after a merge.
- Use: the shipped `models.json` comes first and is never replaced. Community entries are only tried after it, by exact normalised match (no substring match), and are labelled "community": they prefill make, model and type and give recognition hints; they never count as manufacturer-confirmed.
- Quick removal: `blocked` in the same signed file lists entries to drop; a new signed release takes effect at the next pull.

## Contribute (homes to library)

- Payload `{"schema": 1, "install": "<random id>", "appliances": [{brand, model, type, power_w, minutes, parts}]}` over HTTPS to `CONTRIBUTE_URL`. The id is random, rotates every 90 days, and is never published.
- Timing: sent at a random time within the day, at most once a day, only when the list changed, never unless the user has switched sharing on. The random time stops "bought something today" showing in upload times.
- Receiver (owned by Cozify, simplest option a small cloud function): validates with the same filter, splits each payload into separate rows `(brand, model, type, profile, id-window)` on arrival so lists are not stored together, never logs IP or time of day (keeps the date only), keeps raw rows 90 days, rate-limits per IP and network. Until the URL exists the constant is empty: switch, preview and everything else work and nothing is sent. The Settings card says so.
- No public GitHub issue flow (it would show the poster's account). Until the receiver exists a maintainer can collect lists by hand from users who send `export_shared` output on their own initiative.

## Aggregation (in the repo)

A scheduled workflow runs `tools/build_community.py`:

1. Read rows from the receiver's store, normalise brand and model like the catalogue.
2. Count distinct ids inside **one** 90-day window (homes, not months). An id counts only from its second upload day, so a burst of new ids does not count.
3. Thresholds are low at first, because early on there are few homes, and grow with the user base:
   - A make, model and type is listed when at least 2 distinct homes contributed it. A model name is public product information, and the file never says which home had it, so a small fixed floor is enough and does not shut out rare models later.
   - A usage profile (power, run length, part of day) is added when at least `max(3, 5 %)` of the homes that contributed that type agree within the rounding steps. The percentage keeps the profile meaningful as the base grows; the floor of 3 keeps a single home from being read from it.
   - Each entry carries a confidence label (`early` below 10 homes, `normal` from 10) so the integration treats early entries as hints only (prefill and recognition hints, never confirmed).
   - The thresholds are constants in `tools/build_community.py` and can be raised in one place when the base is larger.
4. Flag bursts (many new ids for one model within days) in the pull request for the maintainer.
5. Open a pull request; a maintainer reads and merges; the release is signed by the maintainer's key (kept off the repo). Nothing publishes automatically.

## Why users stay in

The Settings card says it in plain words: "Library: 412 models from other users, updated 3 days ago. 6 of your appliances were recognised thanks to it." Make, model and type prefill from it. The switches are equally easy to turn off; no nagging.

## Withdraw and deletion

Switching off sending stops uploads and drops the id. "Remove local library" deletes the pulled copy. Already counted contributions cannot be deleted because they are only counts without identity; the preview card says so. Raw rows disappear after 90 days.

## Legal point

Because sharing is off until the user switches it on, it is consent given by an active choice. The text of the notice and of the card should still be read by Cozify's legal side before production sends anything; production keeps sending dormant until the receiver exists anyway.

## Build steps

1. Pull: signature check, validation, `Store`, merge after the catalogue, switch "Use the shared library", Settings status, tests (fake server, bad files, wrong signature, oversize, offline).
2. Preview card, filters, usage summary, first-run choice, strings en/sv/fi.
3. Contribute client with `CONTRIBUTE_URL` (dormant until configured), rotating id, random timing.
4. `tools/build_community.py`, signing script, workflow, synthetic tests (below and above k, burst, window counting).
5. Production build: production repo and key constants.

## Needed from Cozify (not code)

- The receiver URL and who runs it, with the retention and abuse rules above.
- A look from Cozify's legal side at the wording of the invitation and the preview.
- Who holds the production signing key and reviews pull requests.
