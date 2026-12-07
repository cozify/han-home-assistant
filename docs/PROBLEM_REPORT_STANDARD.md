# Problem reports from the Cozify Home Assistant integrations: the shared standard (version 3)

Cozify HAN and Cozify HUB let a user report a problem the same way, so that support finds the reports the same way in Freshdesk and one tool decodes both. This file is the standard. Cozify HAN 1.23.1 follows it (`custom_components/cozify_han/report.py`, `tools/decode_report.py`).

Changes in version 3 (2026-12-07): the mail and the file are plain text from top to bottom. The packed block of versions 1 and 2 is gone; the JSON is only in the file, readable. Changes in version 2: a summary in the mail, the function is on in every build, rooms and other devices are never named, and address keys are matched whatever their case.

## Principle

Home Assistant cannot send mail. The integration prepares a finished mail that the user's own mail app sends. Nothing is sent by the integration, and the user sees everything that is sent.

## Where the user finds it

*Settings → Devices & services → the integration → Configure → Report a problem.* It is always there, also when nothing is known to be wrong. The dashboard's diagnostics view has one button that opens the integration page.

Two pages:

1. **What is wrong**: what it is about (a list), when it happened (a list), what happened (free text), and a switch for sending the user's own names.
2. **Send**: a `mailto:` link with recipient, subject and text filled in, and a link to the report file with all the details (a signed link to an authenticated view, valid 30 minutes). The address and subject are also shown as text. Closing the page changes no options and reloads nothing.

## The mail

| Part | Value |
|---|---|
| To | `support@cozify.fi` |
| Subject | `<Product> HomeAssistant: <area in English> (<version>)` |

- `<Product>` is `Cozify HAN` or `Cozify HUB`. The subject starts with it.
- The word `HomeAssistant` (one word, this spelling) is in every subject. Support searches for it.
- Example: `Cozify HAN HomeAssistant: appliance recognition (1.22.0)`.

Body, in this order. **Everything is plain text the user can read. Nothing is packed, encoded or compressed**: nobody wants to send information they cannot read.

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

<Label of a list>: <item>; <item>; ...
Latest events (<n> of <total>; <what the columns are>):
  <one event per line, in words and numbers>

More is in the report file from the same page; attach it if you can.
```

**The summary** is the main things in the report, one line per subject (`Label: value, value`). For HAN: meter (firmware, channel, fuse, cloud), readings (source, stream status, reconnects, last error), now (power, price, cost today), today's split, the appliances with where each name comes from, the household answers, the count of events, open issues, and the latest two warnings or errors. Keep it under about 1100 characters.

**The details** follow as far as they fit: the settings, the lists behind the summary, and the latest events, one per line with the time in the user's time zone. HAN writes an event as `12-07 05:48 0.1 min L2 620 W unknown (-, new)`.

**The length is limited and we live with that.** A `mailto:` link holds about 6000 characters. Try with fewer events and then without the other lists until it fits (HAN tries 40, 25, 15 and 8 events with the lists, then 8 and 0 without). The summary always fits. The user's own words are never cut.

The labels are in English whatever the user's language, so support reads every report the same way. Names are shown or hidden in the text exactly as in the JSON, because the text is built from it.

**The file** has the same head and summary, then all the details with every event, and last the whole report as indented JSON between the lines `-----BEGIN COZIFY HOMEASSISTANT REPORT-----` and `-----END COZIFY HOMEASSISTANT REPORT-----`. It is plain text too, and starts with `Subject:` and `To:` lines. The mail never contains the JSON or the marker lines. Attaching the file is optional: the mail is complete in itself.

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

## The device identifier

The product's own device serial number is included (HAN: the meter's serial number), in the summary line of the mail and in the file, so that support can find the device. It is the one identifier that is sent on purpose; the scrubbing patterns must not remove it, and it is added after scrubbing.

## Never in the report

MAC and IP addresses (check keys case-insensitively: HAN's own key for its wired address is `conf_ethIp`), Wi-Fi names, host names, tokens and keys, mail addresses, entity ids, config entry ids, and the names of rooms and of devices that are not the subject of the report (a device that only changed at the same time as the consumption is written `device 1`, `device 2`). Options that hold such things are reported as "set" or as a count.

The user's own names for the things the report is about (appliances for HAN) are included by default, because a fault such as "the dishwasher is called a washing machine" cannot be found without them. The switch on the first page replaces them with `appliance 1`, `appliance 2` (use a fitting word per product).

A test must prove it: build a report from a setup with known private values and search the whole report for each of them.

## One switch

A constant (`PROBLEM_REPORT` in HAN) turns the whole feature off: the menu item, the dashboard button, the view. It is on in every build, the production one too: the report is a support function, not a test function.

## Texts

Swedish, Finnish and English. No apostrophes in the texts of the pages (they break Home Assistant's text formatting).

## Reading a report

The mail is read as it is, by support and by the developer, and can be pasted into a chat as it is. `python tools/decode_report.py report-file.txt` prints the JSON from the file. It also accepts a file that was quoted (`> `) or has CRLF line ends, and reports made by HAN 1.22.x, which had the data packed. `--fixture path.json` saves it as a test fixture with the user's text removed. The tool needs only Python and is the same for both products.
