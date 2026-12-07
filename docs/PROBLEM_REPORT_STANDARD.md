# Problem reports from the Cozify Home Assistant integrations: the shared standard (version 2)

Cozify HAN and Cozify HUB let a user report a problem the same way, so that support finds the reports the same way in Freshdesk and one tool decodes both. This file is the standard. Cozify HAN 1.22.4 follows it (`custom_components/cozify_han/report.py`, `tools/decode_report.py`).

Changes in version 2 (2026-12-07): a readable summary in the mail, the readable JSON in the file, the function is on in every build, rooms and other devices are never named, and address keys are matched whatever their case.

## Principle

Home Assistant cannot send mail. The integration prepares a finished mail that the user's own mail app sends. Nothing is sent by the integration, and the user sees everything that is sent.

## Where the user finds it

*Settings → Devices & services → the integration → Configure → Report a problem.* It is always there, also when nothing is known to be wrong. The dashboard's diagnostics view has one button that opens the integration page.

Two pages:

1. **What is wrong**: what it is about (a list), when it happened (a list), what happened (free text), and a switch for sending the user's own names.
2. **Send**: a `mailto:` link with recipient, subject and text filled in, and a link to the same report as a file (a signed link to an authenticated view, valid 30 minutes). The address and subject are also shown as text. Closing the page changes no options and reloads nothing.

## The mail

| Part | Value |
|---|---|
| To | `support@cozify.fi` |
| Subject | `<Product> HomeAssistant: <area in English> (<version>)` |

- `<Product>` is `Cozify HAN` or `Cozify HUB`. The subject starts with it.
- The word `HomeAssistant` (one word, this spelling) is in every subject. Support searches for it.
- Example: `Cozify HAN HomeAssistant: appliance recognition (1.22.0)`.

Body, in this order:

```
<integration name> <version> · Home Assistant <version> · <language>
Problem: <area in English>
When: <when in English>

What happened:
<the user's own words, unchanged>

Summary of the data:
<Label>: <value>, <value>
<Label>: <value>
...

The block below is the same data, complete and packed so that it fits in a mail. Please leave it as it is.

-----BEGIN COZIFY HOMEASSISTANT REPORT-----
<URL-safe base64 of zlib-compressed UTF-8 JSON, lines of 76 characters>
-----END COZIFY HOMEASSISTANT REPORT-----
```

**The summary** is the main things in the report as text anyone can read, so that the user sees what is sent and support can read the ticket in Freshdesk without a tool. One line per subject, `Label: value, value`, built from the same JSON as the block (so the same names are hidden when the user turns names off). For HAN: meter (firmware, channel, fuse, cloud), readings (source, stream status, reconnects, last error), now (power, price, cost today), today's split, the appliances with where each name comes from, the household answers, how many events are in the block, open issues, and the latest three warnings or errors. Keep it under about 1100 characters: every character of the summary takes room from the block in the mail link. The block uses the URL-safe base64 alphabet (`-` and `_`), because `+` and `/` each take three characters in a link; the decode tool reads both alphabets.

The labels are in English whatever the user's language, so support reads every report the same way. The user's own text is never translated, shortened or scrubbed above the block: it is theirs.

If the whole `mailto:` link would be longer than 6000 characters, send fewer events (HAN tries 60, 30, 20, 12, 6, 0). If it still does not fit, leave the block out and say instead: "The data did not fit in this mail. Please attach the report file you downloaded from the same page". The file always has the full report and starts with `Subject:` and `To:` lines. After the block the file has the same JSON once more, indented and readable, under the line "The same data, readable (everything the block above contains):", so that anyone can check every value that is sent. The send page says that the block is the same data packed and that the file shows it readable.

## The JSON

```json
{
  "schema": 1,
  "product": "han",
  "kind": "problem",
  "integration": {"domain": "...", "name": "...", "version": "..."},
  "ha": {"version": "...", "language": "...", "time_zone": "...", "currency": "..."},
  "report": {"area": "...", "when": "hour|today|day|week", "made": "<UTC ISO time>", "names": true, "text": "..."},
  "data": { }
}
```

- `product`: `han` or `hub`. `kind`: `problem` (a beta test report would be `beta`).
- `report.area`: shared ids `values`, `connection`, `dashboard`, `other`; each product adds its own (`appliances` and `price` for HAN; for example `devices`, `rules`, `scenes` for HUB).
- `data` is the product's own. Keep it flat and named by what things are, never by entity id.
- `data.log`: the integration's own warnings and errors since start (at most 40 lines), and `data.issues`: the kinds of open repair issues. Both products have these.

## Never in the block

Serial numbers, MAC and IP addresses (check keys case-insensitively: HAN's own key for its wired address is `conf_ethIp`), Wi-Fi names, host names, tokens and keys, mail addresses, entity ids, config entry ids, and the names of rooms and of devices that are not the subject of the report (a device that only changed at the same time as the consumption is written `device 1`, `device 2`). Options that hold such things are reported as "set" or as a count.

The user's own names for the things the report is about (appliances for HAN) are included by default, because a fault such as "the dishwasher is called a washing machine" cannot be found without them. The switch on the first page replaces them with `appliance 1`, `appliance 2` (use a fitting word per product).

A test must prove it: build a report from a setup with known private values and search the whole report for each of them.

## One switch

A constant (`PROBLEM_REPORT` in HAN) turns the whole feature off: the menu item, the dashboard button, the view. It is on in every build, the production one too: the report is a support function, not a test function.

## Texts

Swedish, Finnish and English. No apostrophes in the texts of the pages (they break Home Assistant's text formatting).

## Decoding

`python tools/decode_report.py saved-mail.eml` prints the JSON. It accepts a mail that was quoted (`> `) or has CRLF line ends, and the downloaded file. `--fixture path.json` saves it as a test fixture with the user's text removed. The tool needs only Python and is the same for both products.
