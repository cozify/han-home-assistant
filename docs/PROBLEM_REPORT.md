# Report a problem

When something is wrong, you can send a report to Cozify's support with the data needed to find the fault already in it.

1. Open *Settings → Devices & services → Cozify HAN → Configure → Report a problem*. The dashboard's *Diagnostics* view has a button that takes you to the integration page.
2. Choose what it is about and when it happened, and write what happened in your own words.
3. On the next page, press *Open the mail*. Your mail app opens a finished mail to support@cozify.fi. Read it, add anything you like, and send it.

Nothing is sent by Home Assistant. Your own mail app sends the mail, and you see everything in it first.

If your mail app does not open, or there is more data than fits in a mail link, download the report file from the same page and attach it to a mail to support@cozify.fi. The download link works for 30 minutes.

The feature is in every build, the production one too. A constant (`PROBLEM_REPORT` in `report.py`) can turn it off; where it is off, *Report a problem* is not in the menu.

## What the report contains

- Versions of the integration and Home Assistant, language, time zone and currency.
- The meter's readings and settings as the integration sees them: firmware, fuse, power and energy, price, whether the live stream is used and how it has worked.
- Your settings in the integration (which features are on; not names or addresses).
- The integration's own warnings and errors since Home Assistant started.
- With appliance learning on: your appliances and how each is known, today's split, the events in the period you chose (time, power per phase, length, the name given and why), measured devices, the household answers, and what you have told about your appliances.

## What it contains besides the data

The serial number of the meter, so that support can find the device.

## What it never contains

MAC and IP addresses, Wi-Fi name, passwords or keys, mail addresses, entity ids, and the names of rooms and other devices.

The names of your appliances are included, because a fault such as "the dishwasher is called a washing machine" cannot be found without them. Turn off *Include the names of my appliances* to send them as "appliance 1", "appliance 2".

## For support and developers

Everything in the mail is plain text: your own words, a summary (meter, readings, today, the appliances, the household answers, the latest warnings), the lists behind it and the latest events, one per line. Nothing is packed or encoded. A mail link holds about 6000 characters, so the mail has the latest events only; the report file from the same page has everything, also as plain text, and ends with the whole report as JSON for the developer.

To get the JSON out of a saved report file: `python tools/decode_report.py cozify-han-report-....txt`.

The format is shared with the Cozify HUB integration: see [PROBLEM_REPORT_STANDARD.md](PROBLEM_REPORT_STANDARD.md).
