/*
 * Cozify HAN: a ready-made dashboard.
 *
 * Served by the integration and loaded on every page. From Home Assistant 2026.5
 * it is offered under Community dashboards when adding a dashboard. On older
 * versions use:   strategy:
 *                   type: custom:cozify-han
 *
 * Options (Edit dashboard -> the strategy editor, or YAML):
 *   advanced: false   true adds the Technology and Diagnostics tabs
 *   luxury:   true    glowing cards when button-card is installed (from the Marketplace);
 *                     built-in cards otherwise
 *   entry_id:         which meter, when there are several
 *
 * The entities are looked up with the websocket command cozify_han/dashboard,
 * so renaming them does not break the dashboard.
 */
// Loaded with this file's own "?v=<version>", so that a browser never keeps an old copy of it.
const { costView, PERIODS: COST_PERIODS } = await import(`./cost_view.js${new URL(import.meta.url).search}`);

const TYPE = "cozify-han";
const DOMAIN = "cozify_han";

const STR = {
  en: {
    settings: "Settings", set_on: "On", set_off: "Off", set_learning: "Appliance learning", set_learning_d: "Experimental. Learns which appliance is running.", set_advanced: "Advanced view", set_advanced_d: "Shows the Technology and Diagnostics tabs.", set_features: "Features", set_alarms: "Alarms", al_fuse: "Fuse overload", al_effect: "Effect tariff alarm", al_warning: "warning", al_alarm: "alarm", al_of: "of", al_warns: "Warns at", al_fuse_d: "of the main fuse. Tap to change.", al_limit: "Limit", al_month: "highest of the month", al_own: "your own limit", al_proj: "now heading for", set_library: "Shared library", set_library_d: "Give make, model and type, get what others share.", lib_models: "models from other users", lib_early: "early", lib_none: "Waiting for the first library", lib_off: "Off: only the built-in library is used", set_share: "Share my appliances", set_share_d: "Only make, model and type, never your names or readings.", share_ready: "appliances ready to share", invite_title: "Help the appliance library grow", invite_text: "One tap: give make, model and type, get what others share. You see it first.", share_on: "Thank you for helping", share_off: "Tap to join: give make, model and type, get what others share. You see it first",  set_price: "Price", set_margin: "margin", set_tax: "tax", set_fees: "fees", set_sse: "Live stream", set_sse_d: "Readings arrive at once when the HAN supports it.", set_more: "More", set_configure: "Change settings", set_configure_d: "House and rooms, household, price and tariffs, update interval", set_report: "Report a problem", set_report_d: "A finished mail to support", set_repairs: "Notices and repairs", set_repairs_d: "Things that need your attention", set_note: "Switching appliance learning on or off restarts the integration for a moment. Refresh the page after changing Advanced.",
    overview: "Overview", appliances: "Appliances", tech: "Technology", diagnostics: "Diagnostics",
    power_now: "Power", price_now: "Price", phase_max: "Phases",
    phases: "Phase currents", phase: "Phase", price_power: "Price and power, today",
    per_day: "Consumption per day", power_24h: "Power, 24 h",
    running: "Recognised appliances", none_named: "No appliances named yet. Name an event below and it gets its own card here.",
    name_events: "Name events", pick: "Event to name", name: "Name", category: "Category",
    do_name: "Name it", do_ignore: "Ignore", unknown: "Unknown events",
    unknown_help: "Pick an event, write what it was and press Name it. Give the same name to the same appliance, even if the power differs.",
    no_unknown: "No unknown events right now.",
    learning_off: "Appliance learning is off",
    learning_elsewhere: "Appliance learning works for one Cozify HAN at a time. It is running for another HAN, so it is off here.",
    learning_off_text: "Turn it on to see which appliances are running: **Settings → Devices & services → Cozify HAN → Configure → Appliance learning**. Everything stays in your Home Assistant.",
    integration: "Integration", webui: "HAN WebUI", learn_history: "Learn from history",
    learn_confirm: "Look through the last 7 days of history for appliances? It takes a few minutes and sends no notifications.",
    learning_running: "Learning…", days: "days",
    live: "Live stream (SSE)", sse_off: "The live stream is off in the integration options.",
    source: "Data source", sse: "Live stream (SSE)", polling: "Polling (fallback)", stream_status: "Stream status",
    messages: "Messages since start", reconnects: "Reconnects", last_message: "Last message", last_error: "Last error",
    st_connected: "connected", st_unsupported: "not in firmware", st_error: "error, retrying", st_starting: "starting", st_stopped: "stopped",
    sse_or_polling: "SSE or polling, 24 h",
    learning: "Learning", unknown_cycles: "Unknown cycles", auto: "Recognised automatically", labelled: "Named by you",
    masked: "Masked (EV etc.)", ignored: "Ignored", followed: "Followed devices", power_w: "power",
    temperature: "temperature", switches: "switches/climate", subtracted: "Subtracted power now",
    named: "Named appliances", model: "Trained model", loaded: "loaded", none: "none",
    history_running: "Learning from history", day_of: "day {0} of {1}", cycles_so_far: "cycles so far", started: "started",
    history_last: "Last learning from history", cycles: "cycles", unknown_l: "unknown", known_l: "already known",
    metered: "Metered devices", device: "Device", now: "Now", status: "Status", subtracting: "subtracted",
    learning_n: "learning", mirror: "the meter itself", no_metered: "No metered devices found.",
    hints: "Hints", phase_short: "phase",
    
    
    
    connection: "Connection", voltage: "Voltage", energy: "Energy",
    import_total: "Imported", export_total: "Exported", peak_import: "Peak import", device_info: "Device",
    cloud_7d: "Cloud connection, 7 days", max: "Max",
    no_meter: "No Cozify HAN found. Add the integration first.",
    opt_advanced: "Advanced: Technology and Diagnostics tabs", opt_luxury: "Luxury cards (needs button-card from the Marketplace)",
    opt_entry_id: "Meter",
    when: "When", suggestion: "Suggestion", phases_tbl: "Phases",
    n_conf_online: "Cloud", n_conf_v: "Firmware", n_ip_address: "IP address", n_conf_wifi_ssid: "Wi-Fi",
    n_serial_number: "Serial number", n_mac_address: "MAC", n_conf_fuse: "Main fuse", n_conf_channel: "Update channel",
    n_conf_timezone: "Time zone", n_ts: "Last reading",
    meter_down: "Meter not answering", stream_down: "Live stream down", 
    
    q_title: "What was it?", 
    u_title: "How it is used", u_runs: "Runs about {0} times a day", u_runs_rare: "Has run {0} times in two weeks", u_len: "for about {0} each time", u_every: "about every {0}", u_power: "draws about {0}", u_phase1: "on one phase", u_phaseN: "on {0} phases", u_instant: "starts at full power at once", u_ramps: "ramps up slowly", u_resistive: "pure heat (no motor)", u_motor: "has a motor or compressor", u_part_night: "mostly at night", u_part_morning: "mostly in the morning", u_part_day: "mostly in the daytime", u_part_evening: "mostly in the evening", u_last: "Latest starts", u_none: "Not enough runs yet to describe how it is used.", u_min: "min", u_h: "h", u_use: "Consumption",
    setup_hint: "Get started: three questions about your home", d_tap: "Tap an appliance for its consumption and cost.", d_now: "Now", d_today: "Today", d_week: "7 days", d_month: "This month", d_measured: "Measured by the device itself", d_derived: "Seen in its own temperature", d_named: "Named by you", d_guess: "A guess: confirm it if it is right", 
    flow_base: "Always on", period_title: "Last 7 days and this month", p_week: "7 days", p_month: "Month", p_none: "Collected from today on. Come back tomorrow.", per_total: "Total", fix_new: "Name", fix_make: "Make", optional: "optional", fix_model: "Model", fix_type: "Type", fix_type_custom: "Other type", fix_hint: "Make and model help Cozify HAN recognise it. Example: Miele, WMH 121 WPS.", fix_rename: "Save", fix_confirm: "It is right", fix_remove: "Remove", fix_wrong: "Wrong or unknown", fix_wrong_q: "Is the guess wrong, or do you not know what this is? These events are asked about again, and this guess is not made for this kind of consumption any more.", fix_remove_q: "Remove this appliance? Its events are asked about again.", misplaced: "The meter never reacts to {0} devices. Are they in the right rooms? (Configure → House and rooms)",
    q_started: "something started that drew", q_for: "for", q_times: "This has happened {0} times lately. Name it once and all of them are named.", q_tap: "Tap what it was:", q_other: "Something else? Write its name", q_save: "Save name", q_later: "Ask me later", q_never: "Never ask about this", q_done: "All caught up. New events show up here when something unknown starts.", q_phase1: "one phase", q_phaseN: "{0} phases",
    cost_tab: "Cost", cost_total: "TOTAL COST", cost_period: "Period", cost_charts: "Consumption and price", cost_history: "History", cost_collecting: "collecting history", cost_per_day: "Cost per day", cost_per_week: "Cost per week", cost_per_month: "Cost per month", price_power_t: "Power and price", power_per_phase: "Power per phase", cp_today: "Today", cp_24h: "24 h", cp_7d: "7 d", cp_month: "Month", cp_year: "Year", cpt_today: "TODAY", cpt_24h: "LAST 24 H", cpt_7d: "LAST 7 DAYS", cpt_month: "THIS MONTH", cpt_year: "THIS YEAR", disclaimer: "Cozify supports this integration on a best-effort basis. It is a contribution to the ecosystem by Cozify and open to the community for further development.", today_flow: "Where the electricity went today", flow_title: "Where it went", flow_week: "7 days", flow_month: "Month", flow_unknown: "Unrecognised", flow_known: "identified", flow_none: "No consumption measured yet today", flow_total: "Today",
    
    q_waiting: "{0} more waiting", q_today: "Today", q_yesterday: "Yesterday", q_min: "min", 
    running_w: "Running", off_w: "Off", today_w: "today", report_btn: "Report a problem: Configure → Report a problem", needs_attention: "Needs attention", all_ok: "Everything works",
    cloud_offline: "Not connected to the Cozify cloud", voltage_out: "{0}: voltage {1} V", near_fuse: "{0}: {1} A of the {2} A fuse",
    stream_err: "Live stream: {0}", meter_err: "The meter does not answer", followed_more: "{0} more devices followed, not yet used",
    phases_w: "Phases", fuse_w: "fuse", kw_axis: "kW", price_axis: "c/kWh",
    
    cheap_chip: "Cheap electricity now", price_panel: "Price and cost", p_energy: "Energy", p_spot: "Spot", p_margin: "Margin",
    p_transfer: "Transfer", p_tax: "Tax", p_total: "Total now", cost_today: "Cost today", cost_month: "Cost this month",
    fees_incl: "of which fixed fees", cheapest: "Cheapest {0} h start", 
    t_flat: "Flat", t_day: "Day", t_night: "Night", t_winter_day: "Winter day", t_other_time: "Other time",
    price_setup: "Add transfer, tax and margin under Settings → Devices & services → Cozify HAN → Configure → Price and tariffs to see the real price and cost.",
    strategy_desc: "Power, price, phases and the appliances it recognises. Switch on Advanced for technology and diagnostics.",
  },
  sv: {
    settings: "Inställningar", set_on: "På", set_off: "Av", set_learning: "Apparatinlärning", set_learning_d: "Experimentell. Lär sig vilken apparat som går.", set_advanced: "Avancerad vy", set_advanced_d: "Visar flikarna Teknik och Diagnostik.", set_features: "Funktioner", set_alarms: "Larm", al_fuse: "Säkringsöverlast", al_effect: "Effektavgiftslarm", al_warning: "varning", al_alarm: "larm", al_of: "av", al_warns: "Varnar vid", al_fuse_d: "av huvudsäkringen. Tryck för att ändra.", al_limit: "Gräns", al_month: "månadens högsta", al_own: "din egen gräns", al_proj: "nu på väg mot", set_library: "Delat bibliotek", set_library_d: "Ge fabrikat, modell och typ, få det andra delar.", lib_models: "modeller från andra användare", lib_early: "tidiga", lib_none: "Väntar på det första biblioteket", lib_off: "Av: bara det inbyggda biblioteket används", set_share: "Dela mina apparater", set_share_d: "Bara fabrikat, modell och typ, aldrig dina namn eller värden.", share_ready: "apparater redo att delas", invite_title: "Hjälp apparatbiblioteket att växa", invite_text: "Ett tryck: ge fabrikat, modell och typ, få det andra delar. Du ser det först.", share_on: "Tack för hjälpen", share_off: "Tryck för att vara med: ge fabrikat, modell och typ, få det andra delar. Du ser det först",  set_price: "Pris", set_margin: "marginal", set_tax: "skatt", set_fees: "avgifter", set_sse: "Direktström", set_sse_d: "Värdena kommer direkt när HAN stöder det.", set_more: "Mer", set_configure: "Ändra inställningar", set_configure_d: "Hus och rum, hushåll, pris och tariffer, uppdateringsintervall", set_report: "Rapportera ett fel", set_report_d: "Ett färdigt mejl till supporten", set_repairs: "Meddelanden och reparationer", set_repairs_d: "Sådant som behöver din uppmärksamhet", set_note: "När du slår på eller av apparatinlärning startar integrationen om en kort stund. Uppdatera sidan efter att du ändrat Avancerat.",
    overview: "Översikt", appliances: "Apparater", tech: "Teknik", diagnostics: "Diagnostik",
    power_now: "Effekt", price_now: "Elpris", phase_max: "Fas max",
    phases: "Fasström", phase: "Fas", price_power: "Pris och effekt i dag",
    per_day: "Förbrukning per dygn", power_24h: "Effekt, 24 h",
    running: "Igenkända apparater", none_named: "Inga apparater döpta ännu. Döp en händelse nedan så får den ett eget kort här.",
    name_events: "Döp händelser", pick: "Händelse att döpa", name: "Namn", category: "Kategori",
    do_name: "Döp", do_ignore: "Ignorera", unknown: "Okända händelser",
    unknown_help: "Välj en händelse, skriv vad det var och tryck Döp. Ge samma namn till samma apparat, även om effekten skiljer sig.",
    no_unknown: "Inga okända händelser just nu.",
    learning_off: "Appinlärningen är avstängd",
    learning_elsewhere: "Appinlärningen fungerar för en Cozify HAN åt gången. Den är igång för en annan HAN och därför avstängd här.",
    learning_off_text: "Slå på den för att se vilka apparater som är igång: **Inställningar → Enheter och tjänster → Cozify HAN → Konfigurera → Appinlärning**. Allt stannar i ditt Home Assistant.",
    integration: "Integration", webui: "HAN WebUI", learn_history: "Lär från historik",
    learn_confirm: "Gå igenom de senaste 7 dygnens historik efter apparater? Det tar några minuter och skickar inga notiser.",
    learning_running: "Lär sig…", days: "dygn",
    live: "Liveström (SSE)", sse_off: "Livströmmen är avstängd i integrationens inställningar.",
    source: "Datakälla", sse: "Liveström (SSE)", polling: "Polling (reserv)", stream_status: "Strömmens status",
    messages: "Meddelanden sedan start", reconnects: "Återanslutningar", last_message: "Senaste meddelande", last_error: "Senaste fel",
    st_connected: "ansluten", st_unsupported: "saknas i firmware", st_error: "fel, försöker igen", st_starting: "startar", st_stopped: "stoppad",
    sse_or_polling: "SSE eller polling, 24 h",
    learning: "Inlärning", unknown_cycles: "Okända cykler", auto: "Igenkända automatiskt", labelled: "Döpta av dig",
    masked: "Maskade (elbil m.m.)", ignored: "Ignorerade", followed: "Följda enheter", power_w: "effekt",
    temperature: "temperatur", switches: "brytare/klimat", subtracted: "Avdragen effekt nu",
    named: "Namngivna apparater", model: "Tränad modell", loaded: "laddad", none: "ingen",
    history_running: "Historikinlärning pågår", day_of: "dygn {0} av {1}", cycles_so_far: "cykler hittills", started: "startade",
    history_last: "Senaste historikinlärning", cycles: "cykler", unknown_l: "okända", known_l: "redan kända",
    metered: "Mätande enheter", device: "Enhet", now: "Nu", status: "Status", subtracting: "dras av",
    learning_n: "lär sig", mirror: "mätaren själv", no_metered: "Inga effektmätta enheter hittade.",
    hints: "Ledtrådar", phase_short: "fas",
    
    
    
    connection: "Anslutning", voltage: "Spänning", energy: "Energi",
    import_total: "Import totalt", export_total: "Export totalt", peak_import: "Maxeffekt import", device_info: "Enhet",
    cloud_7d: "Molnanslutning, 7 dygn", max: "Max",
    no_meter: "Ingen Cozify HAN hittades. Lägg till integrationen först.",
    opt_advanced: "Avancerat: flikarna Teknik och Diagnostik", opt_luxury: "Lyxkort (kräver button-card från Marketplace)",
    opt_entry_id: "Mätare",
    when: "När", suggestion: "Förslag", phases_tbl: "Faser",
    n_conf_online: "Moln", n_conf_v: "Programversion", n_ip_address: "IP-adress", n_conf_wifi_ssid: "Wi-Fi",
    n_serial_number: "Serienummer", n_mac_address: "MAC", n_conf_fuse: "Huvudsäkring", n_conf_channel: "Uppdateringskanal",
    n_conf_timezone: "Tidszon", n_ts: "Senaste mätning",
    meter_down: "Mätaren svarar inte", stream_down: "Liveströmmen nere", 
    
    q_title: "Vad var det?", 
    u_title: "Så används den", u_runs: "Går ungefär {0} gånger per dygn", u_runs_rare: "Har gått {0} gånger på två veckor", u_len: "i ungefär {0} åt gången", u_every: "ungefär var {0}", u_power: "drar ungefär {0}", u_phase1: "på en fas", u_phaseN: "på {0} faser", u_instant: "startar på full effekt direkt", u_ramps: "ökar långsamt", u_resistive: "ren värme (ingen motor)", u_motor: "har motor eller kompressor", u_part_night: "mest på natten", u_part_morning: "mest på morgonen", u_part_day: "mest på dagen", u_part_evening: "mest på kvällen", u_last: "Senaste starter", u_none: "För få körningar ännu för att beskriva hur den används.", u_min: "min", u_h: "h", u_use: "Förbrukning",
    setup_hint: "Kom igång: tre frågor om ditt hem", d_tap: "Tryck på en apparat för att se förbrukning och kostnad.", d_now: "Nu", d_today: "I dag", d_week: "7 dagar", d_month: "Den här månaden", d_measured: "Mäts av enheten själv", d_derived: "Syns i sin egen temperatur", d_named: "Namngiven av dig", d_guess: "En gissning: bekräfta om den stämmer", 
    flow_base: "Alltid på", period_title: "Senaste 7 dagarna och den här månaden", p_week: "7 dagar", p_month: "Månad", p_none: "Samlas in från och med i dag. Titta igen i morgon.", per_total: "Totalt", fix_new: "Namn", fix_make: "Märke", optional: "valfritt", fix_model: "Modell", fix_type: "Typ", fix_type_custom: "Annan typ", fix_hint: "Märke och modell hjälper Cozify HAN att känna igen den. Exempel: Miele, WMH 121 WPS.", fix_rename: "Spara", fix_confirm: "Den stämmer", fix_remove: "Ta bort", fix_wrong: "Fel eller okänd", fix_wrong_q: "Är gissningen fel, eller vet du inte vad det här är? Händelserna frågas om igen, och den här gissningen görs inte längre för den här sortens förbrukning.", fix_remove_q: "Ta bort den här apparaten? Dess händelser frågas om igen.", misplaced: "Mätaren reagerar aldrig på {0} enheter. Ligger de i rätt rum? (Konfigurera → Hus och rum)",
    q_started: "startade något som drog", q_for: "i", q_times: "Det här har hänt {0} gånger på sistone. Döp det en gång, så får alla namnet.", q_tap: "Tryck på vad det var:", q_other: "Något annat? Skriv namnet", q_save: "Spara namn", q_later: "Fråga senare", q_never: "Fråga aldrig om detta", q_done: "Allt är besvarat. Nya händelser visas här när något okänt startar.", q_phase1: "en fas", q_phaseN: "{0} faser",
    cost_tab: "Kostnad", cost_total: "TOTAL KOSTNAD", cost_period: "Period", cost_charts: "Förbrukning och pris", cost_history: "Historik", cost_collecting: "samlar historik", cost_per_day: "Kostnad per dygn", cost_per_week: "Kostnad per vecka", cost_per_month: "Kostnad per månad", price_power_t: "Effekt och elpris", power_per_phase: "Effekt per fas", cp_today: "Idag", cp_24h: "24 h", cp_7d: "7 d", cp_month: "Månad", cp_year: "År", cpt_today: "IDAG", cpt_24h: "SENASTE 24 H", cpt_7d: "SENASTE 7 DYGN", cpt_month: "DENNA MÅNAD", cpt_year: "DETTA ÅR", disclaimer: "Cozify stöder den här integrationen i mån av möjlighet. Den är ett bidrag till ekosystemet från Cozify och är öppen för gemenskapen att utveckla vidare.", today_flow: "Vart elen gick i dag", flow_title: "Vart elen gick", flow_week: "7 dagar", flow_month: "Månad", flow_unknown: "Ej igenkänt", flow_known: "identifierat", flow_none: "Ingen förbrukning uppmätt ännu i dag", flow_total: "I dag",
    
    q_waiting: "{0} till väntar", q_today: "Idag", q_yesterday: "Igår", q_min: "min", 
    running_w: "Igång", off_w: "Av", today_w: "i dag", report_btn: "Rapportera ett fel: Konfigurera → Rapportera ett fel", needs_attention: "Behöver åtgärd", all_ok: "Allt fungerar",
    cloud_offline: "Inte ansluten till Cozifys moln", voltage_out: "{0}: spänning {1} V", near_fuse: "{0}: {1} A av säkringens {2} A",
    stream_err: "Liveström: {0}", meter_err: "Mätaren svarar inte", followed_more: "{0} enheter till följs, används inte än",
    phases_w: "Faser", fuse_w: "säkring", kw_axis: "kW", price_axis: "c/kWh",
    
    cheap_chip: "Billig el nu", price_panel: "Pris och kostnad", p_energy: "Energi", p_spot: "Spot", p_margin: "Marginal",
    p_transfer: "Överföring", p_tax: "Skatt", p_total: "Totalt nu", cost_today: "Kostnad i dag", cost_month: "Kostnad denna månad",
    fees_incl: "varav fasta avgifter", cheapest: "Billigaste {0} h börjar", 
    t_flat: "Allmän", t_day: "Dag", t_night: "Natt", t_winter_day: "Vinterdag", t_other_time: "Övrig tid",
    price_setup: "Lägg till överföring, skatt och marginal under Inställningar → Enheter och tjänster → Cozify HAN → Konfigurera → Pris och tariffer för att se verkligt pris och kostnad.",
    strategy_desc: "Effekt, pris, faser och apparaterna den känner igen. Slå på Avancerat för teknik och diagnostik.",
  },
  fi: {
    settings: "Asetukset", set_on: "Päällä", set_off: "Pois", set_learning: "Laitteiden oppiminen", set_learning_d: "Kokeellinen. Oppii, mikä laite on käynnissä.", set_advanced: "Laaja näkymä", set_advanced_d: "Näyttää Tekniikka- ja Diagnostiikka-välilehdet.", set_features: "Toiminnot", set_alarms: "Hälytykset", al_fuse: "Sulakkeen ylikuorma", al_effect: "Tehomaksuhälytys", al_warning: "varoitus", al_alarm: "hälytys", al_of: "/", al_warns: "Varoittaa", al_fuse_d: "pääsulakkeesta. Napauta muuttaaksesi.", al_limit: "Raja", al_month: "kuukauden suurin", al_own: "oma rajasi", al_proj: "nyt matkalla kohti", set_library: "Jaettu kirjasto", set_library_d: "Anna merkki, malli ja tyyppi, saat sen mitä muut jakavat.", lib_models: "mallia muilta käyttäjiltä", lib_early: "alustavaa", lib_none: "Odottaa ensimmäistä kirjastoa", lib_off: "Pois: vain sisäänrakennettua kirjastoa käytetään", set_share: "Jaa laitteeni", set_share_d: "Vain merkki, malli ja tyyppi, ei koskaan nimiäsi tai lukemia.", share_ready: "laitetta valmiina jaettavaksi", invite_title: "Auta laitekirjastoa kasvamaan", invite_text: "Yksi napautus: anna merkki, malli ja tyyppi, saat sen mitä muut jakavat. Näet ne ensin.", share_on: "Kiitos avusta", share_off: "Napauta liittyäksesi: anna merkki, malli ja tyyppi, saat sen mitä muut jakavat. Näet ne ensin",  set_price: "Hinta", set_margin: "marginaali", set_tax: "vero", set_fees: "maksut", set_sse: "Suora virta", set_sse_d: "Lukemat tulevat heti, kun HAN tukee sitä.", set_more: "Lisää", set_configure: "Muuta asetuksia", set_configure_d: "Talo ja huoneet, kotitalous, hinta ja tariffit, päivitysväli", set_report: "Ilmoita viasta", set_report_d: "Valmis viesti tukeen", set_repairs: "Ilmoitukset ja korjaukset", set_repairs_d: "Asiat, jotka tarvitsevat huomiotasi", set_note: "Kun kytket laitteiden oppimisen päälle tai pois, integraatio käynnistyy hetkeksi uudelleen. Päivitä sivu, kun olet muuttanut Edistynyt-asetusta.",
    overview: "Yleiskatsaus", appliances: "Laitteet", tech: "Tekniikka", diagnostics: "Diagnostiikka",
    power_now: "Teho", price_now: "Hinta", phase_max: "Vaiheet",
    phases: "Vaihevirrat", phase: "Vaihe", price_power: "Hinta ja teho tänään",
    per_day: "Kulutus päivittäin", power_24h: "Teho, 24 h",
    running: "Tunnistetut laitteet", none_named: "Laitteita ei ole vielä nimetty. Nimeä tapahtuma alla, niin se saa oman korttinsa tähän.",
    name_events: "Nimeä tapahtumia", pick: "Nimettävä tapahtuma", name: "Nimi", category: "Luokka",
    do_name: "Nimeä", do_ignore: "Ohita", unknown: "Tuntemattomat tapahtumat",
    unknown_help: "Valitse tapahtuma, kirjoita mikä se oli ja paina Nimeä. Anna samalle laitteelle sama nimi, vaikka teho vaihtelisi.",
    no_unknown: "Ei tuntemattomia tapahtumia juuri nyt.",
    learning_off: "Laitteiden tunnistus on pois päältä",
    learning_elsewhere: "Laitteiden tunnistus toimii yhdelle Cozify HANille kerrallaan. Se on käytössä toisella HANilla, joten täällä se on pois päältä.",
    learning_off_text: "Ota se käyttöön nähdäksesi mitkä laitteet ovat päällä: **Asetukset → Laitteet ja palvelut → Cozify HAN → Määritä → Laitteiden tunnistus**. Kaikki pysyy omassa Home Assistantissasi.",
    integration: "Integraatio", webui: "HAN WebUI", learn_history: "Opi historiasta",
    learn_confirm: "Käydäänkö viimeisen 7 vuorokauden historia läpi laitteiden varalta? Se kestää muutaman minuutin eikä lähetä ilmoituksia.",
    learning_running: "Oppii…", days: "vrk",
    live: "Livevirta (SSE)", sse_off: "Livevirta on pois päältä integraation asetuksissa.",
    source: "Tietolähde", sse: "Livevirta (SSE)", polling: "Kysely (varalla)", stream_status: "Virran tila",
    messages: "Viestejä käynnistyksestä", reconnects: "Uudelleenyhdistykset", last_message: "Viimeisin viesti", last_error: "Viimeisin virhe",
    st_connected: "yhdistetty", st_unsupported: "ei laiteohjelmistossa", st_error: "virhe, yritetään uudelleen", st_starting: "käynnistyy", st_stopped: "pysäytetty",
    sse_or_polling: "SSE vai kysely, 24 h",
    learning: "Oppiminen", unknown_cycles: "Tuntemattomat jaksot", auto: "Tunnistettu automaattisesti", labelled: "Sinun nimeämäsi",
    masked: "Maskattu (sähköauto ym.)", ignored: "Ohitettu", followed: "Seuratut laitteet", power_w: "teho",
    temperature: "lämpötila", switches: "kytkimet/ilmasto", subtracted: "Vähennetty teho nyt",
    named: "Nimetyt laitteet", model: "Koulutettu malli", loaded: "ladattu", none: "ei",
    history_running: "Historiasta oppiminen käynnissä", day_of: "vrk {0}/{1}", cycles_so_far: "jaksoa tähän mennessä", started: "alkoi",
    history_last: "Viimeisin historiasta oppiminen", cycles: "jaksoa", unknown_l: "tuntematonta", known_l: "jo tunnettua",
    metered: "Mittaavat laitteet", device: "Laite", now: "Nyt", status: "Tila", subtracting: "vähennetään",
    learning_n: "oppii", mirror: "mittari itse", no_metered: "Tehoa mittaavia laitteita ei löytynyt.",
    hints: "Vihjeet", phase_short: "vaihe",
    
    
    
    connection: "Yhteys", voltage: "Jännite", energy: "Energia",
    import_total: "Ostettu yhteensä", export_total: "Myyty yhteensä", peak_import: "Huipputeho", device_info: "Laite",
    cloud_7d: "Pilviyhteys, 7 vrk", max: "Maks.",
    no_meter: "Cozify HAN -integraatiota ei löytynyt. Lisää integraatio ensin.",
    opt_advanced: "Edistynyt: Tekniikka- ja Diagnostiikka-välilehdet", opt_luxury: "Ylelliset kortit (vaatii button-cardin Marketplacesta)",
    opt_entry_id: "Mittari",
    when: "Milloin", suggestion: "Ehdotus", phases_tbl: "Vaiheet",
    n_conf_online: "Pilvi", n_conf_v: "Laiteohjelmisto", n_ip_address: "IP-osoite", n_conf_wifi_ssid: "Wi-Fi",
    n_serial_number: "Sarjanumero", n_mac_address: "MAC", n_conf_fuse: "Pääsulake", n_conf_channel: "Päivityskanava",
    n_conf_timezone: "Aikavyöhyke", n_ts: "Viimeisin lukema",
    meter_down: "Mittari ei vastaa", stream_down: "Livevirta katkennut", 
    
    q_title: "Mikä se oli?", 
    u_title: "Näin sitä käytetään", u_runs: "Käy noin {0} kertaa vuorokaudessa", u_runs_rare: "On käynyt {0} kertaa kahdessa viikossa", u_len: "noin {0} kerrallaan", u_every: "noin {0} välein", u_power: "ottaa noin {0}", u_phase1: "yhdellä vaiheella", u_phaseN: "{0} vaiheella", u_instant: "käynnistyy heti täydellä teholla", u_ramps: "teho nousee hitaasti", u_resistive: "pelkkää lämpöä (ei moottoria)", u_motor: "siinä on moottori tai kompressori", u_part_night: "enimmäkseen yöllä", u_part_morning: "enimmäkseen aamulla", u_part_day: "enimmäkseen päivällä", u_part_evening: "enimmäkseen illalla", u_last: "Viimeisimmät käynnistykset", u_none: "Käyttökertoja on vielä liian vähän käytön kuvaamiseen.", u_min: "min", u_h: "h", u_use: "Kulutus",
    setup_hint: "Aloita: kolme kysymystä kodistasi", d_tap: "Napauta laitetta nähdäksesi kulutuksen ja kustannuksen.", d_now: "Nyt", d_today: "Tänään", d_week: "7 päivää", d_month: "Tämä kuukausi", d_measured: "Laite mittaa itse", d_derived: "Näkyy omassa lämpötilassaan", d_named: "Sinun nimeämäsi", d_guess: "Arvaus: vahvista, jos se on oikein", 
    flow_base: "Aina päällä", period_title: "Viimeiset 7 päivää ja tämä kuukausi", p_week: "7 päivää", p_month: "Kuukausi", p_none: "Kerätään tästä päivästä alkaen. Katso huomenna uudelleen.", per_total: "Yhteensä", fix_new: "Nimi", fix_make: "Merkki", optional: "valinnainen", fix_model: "Malli", fix_type: "Tyyppi", fix_type_custom: "Muu tyyppi", fix_hint: "Merkki ja malli auttavat Cozify HANia tunnistamaan sen. Esimerkki: Miele, WMH 121 WPS.", fix_rename: "Tallenna", fix_confirm: "Se on oikein", fix_remove: "Poista", fix_wrong: "Väärä tai tuntematon", fix_wrong_q: "Onko arvaus väärä, tai etkö tiedä mikä tämä on? Tapahtumista kysytään uudelleen, eikä tätä arvausta enää tehdä tällaiselle kulutukselle.", fix_remove_q: "Poistetaanko tämä laite? Sen tapahtumista kysytään uudelleen.", misplaced: "Mittari ei koskaan reagoi {0} laitteeseen. Ovatko ne oikeissa huoneissa? (Määritä → Talo ja huoneet)",
    q_started: "käynnistyi jotain, joka otti", q_for: "", q_times: "Tämä on tapahtunut {0} kertaa viime aikoina. Nimeä kerran, niin kaikki saavat nimen.", q_tap: "Napauta, mikä se oli:", q_other: "Jokin muu? Kirjoita nimi", q_save: "Tallenna nimi", q_later: "Kysy myöhemmin", q_never: "Älä kysy tästä enää", q_done: "Kaikkeen on vastattu. Uudet tapahtumat näkyvät tässä, kun jotain tuntematonta käynnistyy.", q_phase1: "yksi vaihe", q_phaseN: "{0} vaihetta",
    cost_tab: "Kustannus", cost_total: "KOKONAISKUSTANNUS", cost_period: "Jakso", cost_charts: "Kulutus ja hinta", cost_history: "Historia", cost_collecting: "kerätään historiaa", cost_per_day: "Kustannus päivässä", cost_per_week: "Kustannus viikossa", cost_per_month: "Kustannus kuukaudessa", price_power_t: "Teho ja sähkön hinta", power_per_phase: "Teho vaiheittain", cp_today: "Tänään", cp_24h: "24 h", cp_7d: "7 pv", cp_month: "Kuukausi", cp_year: "Vuosi", cpt_today: "TÄNÄÄN", cpt_24h: "VIIMEISET 24 H", cpt_7d: "VIIMEISET 7 PÄIVÄÄ", cpt_month: "TÄMÄ KUUKAUSI", cpt_year: "TÄMÄ VUOSI", disclaimer: "Cozify tukee tätä integraatiota mahdollisuuksien mukaan. Se on Cozifyn panos ekosysteemiin ja avoin yhteisön jatkokehitykselle.", today_flow: "Mihin sähkö meni tänään", flow_title: "Mihin sähkö meni", flow_week: "7 päivää", flow_month: "Kuukausi", flow_unknown: "Tunnistamaton", flow_known: "tunnistettu", flow_none: "Kulutusta ei ole vielä mitattu tänään", flow_total: "Tänään",
    
    q_waiting: "{0} odottaa vielä", q_today: "Tänään", q_yesterday: "Eilen", q_min: "min", 
    running_w: "Päällä", off_w: "Pois", today_w: "tänään", report_btn: "Ilmoita viasta: Määritä → Ilmoita viasta", needs_attention: "Vaatii huomiota", all_ok: "Kaikki toimii",
    cloud_offline: "Ei yhteyttä Cozifyn pilveen", voltage_out: "{0}: jännite {1} V", near_fuse: "{0}: {1} A / sulake {2} A",
    stream_err: "Livevirta: {0}", meter_err: "Mittari ei vastaa", followed_more: "{0} muuta laitetta seurataan, ei vielä käytössä",
    phases_w: "Vaiheet", fuse_w: "sulake", kw_axis: "kW", price_axis: "c/kWh",
    
    cheap_chip: "Halpaa sähköä nyt", price_panel: "Hinta ja kustannus", p_energy: "Energia", p_spot: "Pörssi", p_margin: "Marginaali",
    p_transfer: "Siirto", p_tax: "Vero", p_total: "Yhteensä nyt", cost_today: "Kustannus tänään", cost_month: "Kustannus tässä kuussa",
    fees_incl: "josta kiinteät maksut", cheapest: "Halvin {0} h alkaa", 
    t_flat: "Yleis", t_day: "Päivä", t_night: "Yö", t_winter_day: "Talvipäivä", t_other_time: "Muu aika",
    price_setup: "Lisää siirto, vero ja marginaali kohdassa Asetukset → Laitteet ja palvelut → Cozify HAN → Määritä → Hinta ja tariffit, niin näet todellisen hinnan ja kustannuksen.",
    strategy_desc: "Teho, hinta, vaiheet ja tunnistetut laitteet. Valitse Edistynyt nähdäksesi tekniikan ja diagnostiikan.",
  },
};

// No language setting of its own: the dashboard follows Home Assistant's language (English as fallback).
const lang = (hass) => {
  const l = ((hass && ((hass.locale && hass.locale.language) || hass.language)) || navigator.language || "en")
    .slice(0, 2).toLowerCase();
  return STR[l] ? l : "en";
};
const T = (l, key, ...args) => {
  let s = (STR[l] && STR[l][key]) || STR.en[key] || key;
  args.forEach((a, i) => { s = s.replace(`{${i}}`, a); });
  return s;
};

// --- luxury building blocks (custom:button-card, styles inline) ----------------
// zones: [[upper limit, "r,g,b"], ...]; the last one is used above every limit
const zoneJs = (zones, valueJs) =>
  `const z=${JSON.stringify(zones)}; const v=(${valueJs}); let c=z[z.length-1][1]; ` +
  `for (const [lim, rgb] of z) { if (v < lim) { c = rgb; break; } } `;

function luxStat({ entity, name, icon, valueJs, textJs, subJs, zones, update }) {
  const z = zoneJs(zones, valueJs);
  return {
    type: "custom:button-card", entity, name, icon, show_state: false,
    triggers_update: update || [entity],
    tap_action: { action: "more-info" },
    custom_fields: {
      val: `[[[ return ${textJs}; ]]]`,
      sub: subJs ? `[[[ return ${subJs}; ]]]` : "",
    },
    styles: {
      card: [
        { padding: "12px 14px" }, { "border-radius": "20px" }, { height: "118px" },
        { background: `[[[ ${z} return 'linear-gradient(135deg, rgba(' + c + ',0.30) 0%, rgba(' + c + ',0.05) 100%)'; ]]]` },
        { border: `[[[ ${z} return '1px solid rgba(' + c + ',0.65)'; ]]]` },
        { "box-shadow": `[[[ ${z} return '0 0 18px rgba(' + c + ',0.35)'; ]]]` },
      ],
      grid: [{ "grid-template-areas": "\"i n\" \"val val\" \"sub sub\"" }, { "grid-template-columns": "26px 1fr" },
        { "grid-template-rows": "auto 1fr auto" }, { "column-gap": "6px" }],
      icon: [{ width: "22px" }, { color: `[[[ ${z} return 'rgb(' + c + ')'; ]]]` },
        { filter: `[[[ ${z} return 'drop-shadow(0 0 6px rgba(' + c + ',0.9))'; ]]]` }],
      name: [{ "justify-self": "start" }, { "font-size": "13px" }, { "font-weight": "600" },
        { "white-space": "nowrap" }, { overflow: "hidden" }, { "text-overflow": "ellipsis" }],
      custom_fields: {
        val: [{ "justify-self": "start" }, { "font-size": "24px" }, { "white-space": "nowrap" }, { "font-weight": "300" }, { "line-height": "1.1" },
          { color: `[[[ ${z} return 'rgb(' + c + ')'; ]]]` }],
        sub: [{ "justify-self": "start" }, { "font-size": "11px" }, { color: "var(--secondary-text-color)" },
          { "white-space": "nowrap" }],
      },
    },
  };
}

function luxButton({ name, icon, rgb, tap_action, entity, nameJs, busyJs, desc }) {
  const busy = busyJs ? `(${busyJs})` : "false";
  const card = {
    type: "custom:button-card", name: nameJs ? `[[[ return ${nameJs}; ]]]` : name,
    icon: busyJs ? `[[[ return ${busy} ? 'mdi:loading' : '${icon}'; ]]]` : icon,
    show_state: false, tap_action, hold_action: entity ? { action: "more-info" } : { action: "none" },
    styles: {
      card: [{ padding: "10px 14px" }, { "border-radius": "18px" }, { height: "100%" },
        { background: `linear-gradient(135deg, rgba(${rgb},0.28) 0%, rgba(${rgb},0.06) 100%)` },
        { border: `1px solid rgba(${rgb},0.6)` },
        { "box-shadow": `0 0 14px rgba(${rgb},0.30)` },
        { animation: busyJs ? `[[[ return ${busy} ? 'chpuls 1.6s ease-in-out infinite' : 'none'; ]]]` : "none" }],
      grid: [{ "grid-template-areas": desc ? "\"i n\" \"i d\"" : "\"i n\"" }, { "grid-template-columns": "28px minmax(0, 1fr)" }, { "column-gap": "8px" }],
      icon: [{ width: "22px" }, { color: `rgb(${rgb})` }, { filter: `drop-shadow(0 0 5px rgba(${rgb},0.9))` },
        { animation: busyJs ? `[[[ return ${busy} ? 'rotating 1.2s linear infinite' : 'none'; ]]]` : "none" }],
      name: [{ "justify-self": "start" }, { "font-size": "14px" }, { "font-weight": "600" },
        { "white-space": "normal" }, { "text-align": "left" }, { "line-height": "1.2" }],
    },
    extra_styles: `@keyframes chpuls { 0%,100% { box-shadow: 0 0 10px rgba(${rgb},0.35); } 50% { box-shadow: 0 0 26px rgba(${rgb},0.95); } }`,
  };
  if (desc) {
    card.custom_fields = { d: desc };
    card.styles.custom_fields = { d: [{ "justify-self": "start" }, { "white-space": "normal" }, { "min-width": "0" }, { "font-size": "11px" }, { opacity: "0.65" }, { "text-align": "left" }, { "line-height": "1.25" }, { "margin-top": "2px" }] };
  }
  if (entity) card.entity = entity;
  return card;
}

function luxAppliance(entity, l) {
  const heat = "entity.attributes.category === 'heating' || entity.attributes.category === 'sauna'";
  const on = "entity && entity.state === 'on'";
  const rgb = `(${heat} ? '255,112,67' : '255,179,0')`;
  const words = JSON.stringify({ on: l === "sv" ? "Igång" : l === "fi" ? "Päällä" : "Running",
    off: l === "sv" ? "Av" : l === "fi" ? "Pois" : "Off", today: l === "sv" ? "i dag" : l === "fi" ? "tänään" : "today" });
  const comma = l === "en" ? "." : ",";
  return {
    type: "custom:button-card", entity, show_state: false, triggers_update: [entity],
    tap_action: { action: "more-info" },
    custom_fields: {
      st: `[[[ const w=${words}; if (!entity) return '–'; return entity.state === 'on' ? w.on : w.off; ]]]`,
      info: `[[[ const w=${words}; const a = entity ? entity.attributes : {}; const o = []; ` +
        `if (a.last_power_w) o.push((a.last_power_w / 1000).toFixed(1).replace('.', '${comma}') + ' kW'); ` +
        `if (a.last_end) o.push(new Date(a.last_end).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'})); ` +
        `if (a.energy_today_kwh != null) o.push(Number(a.energy_today_kwh).toFixed(1).replace('.', '${comma}') + ' kWh ' + w.today); ` +
        `return o.join(' · '); ]]]`,
    },
    styles: {
      card: [{ padding: "12px 14px" }, { "border-radius": "18px" }, { height: "100%" }, { transition: "all 0.4s ease" },
        { background: `[[[ if (!(${on})) return 'var(--ha-card-background, var(--card-background-color))'; const c = ${rgb}; return 'linear-gradient(135deg, rgba(' + c + ',0.32) 0%, rgba(' + c + ',0.08) 100%)'; ]]]` },
        { border: `[[[ if (!(${on})) return '1px solid rgba(255,255,255,0.06)'; return '1px solid rgba(' + ${rgb} + ',0.75)'; ]]]` },
        { "box-shadow": `[[[ if (!(${on})) return 'none'; return '0 0 18px rgba(' + ${rgb} + ',0.40)'; ]]]` }],
      grid: [{ "grid-template-areas": "\"i n\" \"st st\" \"info info\"" }, { "grid-template-columns": "30px 1fr" },
        { "grid-template-rows": "auto 1fr auto" }, { "column-gap": "8px" }],
      icon: [{ width: "26px" },
        { color: `[[[ return (${on}) ? 'rgb(' + ${rgb} + ')' : 'var(--secondary-text-color)'; ]]]` },
        { filter: `[[[ return (${on}) ? 'drop-shadow(0 0 6px rgba(' + ${rgb} + ',0.9))' : 'none'; ]]]` }],
      name: [{ "justify-self": "start" }, { "font-size": "14px" }, { "font-weight": "600" }, { "white-space": "nowrap" },
        { overflow: "hidden" }, { "text-overflow": "ellipsis" }],
      custom_fields: {
        st: [{ "justify-self": "start" }, { "font-size": "26px" }, { "font-weight": "300" }, { "line-height": "1.2" }, { "margin-top": "4px" }],
        info: [{ "justify-self": "start" }, { "font-size": "12px" }, { "white-space": "normal" }, { "text-align": "left" },
          { color: "var(--secondary-text-color)" }],
      },
    },
  };
}


// --- shared with the Cozify Hub dashboard: chips, compact tiles and glass panels ----------
const OFF_BG = "var(--ha-card-background, var(--card-background-color))";
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const sized = (card, columns) => ({ ...card, grid_options: { columns, rows: "auto" } });

// A compact glowing tile: three per row on a phone (12-column section grid, 4 each).
function luxTile({ entity, name, rgbJs, onJs, stJs, tap, update }) {
  const on = `(entity && (${onJs}))`;
  return sized({
    type: "custom:button-card", entity, name, show_state: false, triggers_update: update || [entity],
    tap_action: tap || { action: "more-info" }, hold_action: { action: "more-info" },
    custom_fields: { st: `[[[ if (!entity) return '–'; return ${stJs}; ]]]` },
    styles: {
      card: [{ padding: "10px 10px 9px" }, { "border-radius": "18px" }, { height: "100%" }, { "min-height": "84px" },
        { transition: "all 0.35s ease" },
        { background: `[[[ if (!${on}) return '${OFF_BG}'; const c = ${rgbJs}; return 'linear-gradient(135deg, rgba(' + c + ',0.32) 0%, rgba(' + c + ',0.08) 100%)'; ]]]` },
        { border: `[[[ if (!${on}) return '1px solid rgba(255,255,255,0.06)'; return '1px solid rgba(' + (${rgbJs}) + ',0.75)'; ]]]` },
        { "box-shadow": `[[[ if (!${on}) return 'none'; return '0 0 18px rgba(' + (${rgbJs}) + ',0.40)'; ]]]` }],
      grid: [{ "grid-template-areas": "\"i\" \"n\" \"st\"" }, { "grid-template-columns": "1fr" },
        { "grid-template-rows": "auto 1fr auto" }, { "row-gap": "4px" }],
      img_cell: [{ "justify-self": "start" }, { width: "24px" }, { height: "24px" }],
      icon: [{ width: "22px" },
        { color: `[[[ return ${on} ? 'rgb(' + (${rgbJs}) + ')' : 'var(--secondary-text-color)'; ]]]` },
        { filter: `[[[ return ${on} ? 'drop-shadow(0 0 6px rgba(' + (${rgbJs}) + ',0.9))' : 'none'; ]]]` }],
      name: [{ "justify-self": "start" }, { "align-self": "start" }, { "text-align": "left" }, { "font-size": "12px" },
        { "font-weight": "600" }, { "line-height": "1.25" }, { "white-space": "normal" }, { overflow: "hidden" },
        { display: "-webkit-box" }, { "-webkit-line-clamp": "2" }, { "-webkit-box-orient": "vertical" }, { "max-width": "100%" }],
      custom_fields: {
        st: [{ "justify-self": "start" }, { "font-size": "15px" }, { "font-weight": "500" }, { "line-height": "1.2" },
          { "white-space": "nowrap" }, { overflow: "hidden" }, { "text-overflow": "ellipsis" }, { "max-width": "100%" }, { "text-align": "left" },
          { color: `[[[ return ${on} ? 'rgb(' + (${rgbJs}) + ')' : 'var(--primary-text-color)'; ]]]` }],
      },
    },
    extra_styles: "ha-card:active { transform: scale(0.97); }",
  }, 4);
}

const CHIP = (rgb) => `display:inline-flex;align-items:center;gap:6px;padding:6px 12px;border-radius:999px;` +
  `font-size:13px;font-weight:600;white-space:nowrap;background:linear-gradient(135deg,rgba(${rgb},0.30),rgba(${rgb},0.08));` +
  `border:1px solid rgba(${rgb},0.7);box-shadow:0 0 12px rgba(${rgb},0.35);color:var(--primary-text-color)`;
const chipHtml = (rgb, icon, textJs) => `'<span style="${CHIP(rgb)}"><ha-icon icon="${icon}" style="--mdc-icon-size:16px;color:rgb(${rgb})"></ha-icon>' + ${textJs} + '</span>'`;

// A row of chips that disappears when there is nothing to show.
function chipCard({ update, htmlJs, tap, visibility }) {
  return {
    ...(visibility ? { visibility } : {}),
    type: "custom:button-card", entity: update[0], triggers_update: update, show_name: false, show_icon: false,
    show_state: false, tap_action: tap || { action: "none" }, hold_action: { action: "none" },
    custom_fields: { chips: `[[[ ${htmlJs} ]]]` },
    styles: {
      card: [{ background: "none" }, { border: "none" }, { "box-shadow": "none" }, { padding: "0" }, { overflow: "visible" },
        { display: `[[[ const __f = () => { ${htmlJs} }; return __f() ? 'block' : 'none'; ]]]` }],
      grid: [{ "grid-template-areas": "\"chips\"" }],
      custom_fields: { chips: [{ "justify-self": "start" }] },
    },
    grid_options: { columns: "full", rows: "auto" },
  };
}

// A glass panel whose border and glow follow a colour; the body is HTML built in a template.
function luxPanel({ entity, update, htmlJs, rgbJs, inside }) {
  // inside: cards shown in the same frame under the text (field name -> card); they take the frame's glass
  const fields = { body: `[[[ ${PANEL_JS} ${htmlJs} ]]]` };
  const areas = ["body"];
  const fieldStyles = { body: [{ "justify-self": "stretch" }, { "text-align": "left" }, { "font-size": "14px" }, { "line-height": "1.45" },
    { "white-space": "normal" }, { "overflow-wrap": "break-word" }, { "min-width": "0" }] };
  for (const [key, card] of Object.entries(inside || {})) {
    fields[key] = { card };
    areas.push(key);
    fieldStyles[key] = [{ "justify-self": "stretch" }, { "min-width": "0" }, { "margin-top": "10px" },
      { "--ha-card-background": "transparent" }, { "--ha-card-box-shadow": "none" }, { "--ha-card-border-width": "0px" },
      { "--ha-card-border-radius": "0px" }];
  }
  return {
    type: "custom:button-card", entity, triggers_update: update, show_name: false, show_icon: false, show_state: false,
    tap_action: { action: "none" }, hold_action: { action: "none" },
    custom_fields: fields,
    styles: {
      card: [{ padding: "14px 16px" }, { "border-radius": "20px" },
        { background: `[[[ ${PANEL_JS} const c = ${rgbJs}; return 'linear-gradient(135deg, rgba(' + c + ',0.16) 0%, rgba(' + c + ',0.03) 100%)'; ]]]` },
        { border: `[[[ ${PANEL_JS} return '1px solid rgba(' + (${rgbJs}) + ',0.55)'; ]]]` },
        { "box-shadow": `[[[ ${PANEL_JS} return '0 0 18px rgba(' + (${rgbJs}) + ',0.25)'; ]]]` }],
      grid: [{ "grid-template-areas": areas.map((k) => `"${k}"`).join(" ") }, { "grid-template-columns": "minmax(0, 1fr)" }],
      custom_fields: fieldStyles,
    },
    grid_options: { columns: "full", rows: "auto" },
  };
}
// Escapes text for the HTML that button-card renders from a template: names and errors come from
// users and other integrations and must never become markup.
const ESC_JS = `((s) => String(s ?? '').replace(/[&<>"']/g, (c) => '&#' + c.charCodeAt(0) + ';'))`;
// Helpers available inside the panels' templates
const PANEL_JS = `const escH = ${ESC_JS};
  const loc = (n) => ((window.__cozifyHanDevNames || {})[n] || n);
  const dot = (rgb) => '<span style="display:inline-block;width:9px;height:9px;border-radius:50%;flex:none;' +
    'background:rgb(' + rgb + ');box-shadow:0 0 6px rgba(' + rgb + ',0.9);margin-top:6px"></span>';
  const line = (rgb, label, value) => '<div style="display:flex;gap:10px;align-items:flex-start;padding:4px 0;' +
    'border-bottom:1px solid rgba(255,255,255,0.06)">' + dot(rgb) +
    '<div style="flex:1;min-width:0;overflow-wrap:anywhere;color:var(--secondary-text-color)">' + label + '</div>' +
    '<div style="text-align:right;flex:none;max-width:60%;overflow-wrap:anywhere">' + value + '</div></div>';
  const muted = (t) => '<span style="color:var(--secondary-text-color);font-size:12px">' + t + '</span>';
  const st = (id) => (id && states[id] ? states[id].state : null);
  const at = (id, a) => (id && states[id] ? states[id].attributes[a] : undefined);
  const num = (v, d) => { const n = parseFloat(v); return Number.isNaN(n) ? null : n; };
  const when = (iso) => { if (!iso) return '–'; const d = new Date(iso); const p = (n) => String(n).padStart(2, '0');
    return d.getDate() + '.' + (d.getMonth() + 1) + '. ' + p(d.getHours()) + ':' + p(d.getMinutes()); };
  const GREEN = '102,187,106', RED = '239,83,80', AMBER = '255,179,0', GREY = '144,164,174', BLUE = '100,181,246';`;

// --- views -------------------------------------------------------------------
const heading = (text, icon) => ({ type: "heading", heading: text, icon });
const grid2 = (cards) => ({ type: "grid", columns: 2, square: false, cards });
const grid3 = (cards) => ({ type: "grid", columns: 3, square: false, cards });
const full = (card) => ({ ...card, grid_options: { columns: "full", rows: "auto" } });

// The very top: a flame and the name of every appliance that is running (no watts), and one red
// chip when the meter or the live stream has stopped. Both disappear when there is nothing to say.
// The legend dot shows the series colour, not the thresholds: use the colour of the price now.
function priceColor(hass, pr, lo, hi) {
  const v = parseFloat((hass.states[pr] || {}).state);
  return Number.isNaN(v) || v < lo ? "#66bb6a" : v < hi ? "#ffa726" : "#ef5350";
}
const comma_of = (l) => (l === "en" ? "." : ",");
const tariffNames = (l) => Object.fromEntries(["flat", "day", "night", "winter_day", "other_time"].map((k) => [k, T(l, "t_" + k)]));

// advanced: the diagnostics view's path, or false
function statusChips(m, e, l, hass, advanced) {
  const cards = [];
  const apps = m.appliances.map((id) => ({ id, n: esc(shortName(hass, id)) }));
  const lit = [...apps.map((a) => a.id), ...(e.cheap_now ? [e.cheap_now] : [])];
  if (lit.length) {
    cards.push(chipCard({ update: lit,
      visibility: [{ condition: "or", conditions: lit.map((id) => ({ condition: "state", entity: id, state: "on" })) }], htmlJs: `
      const A = ${JSON.stringify(apps)}, cheap = ${JSON.stringify(e.cheap_now || null)};
      const chips = A.filter((a) => (states[a.id] || {}).state === 'on').map((a) => ${chipHtml("255,112,67", "mdi:fire", "a.n")});
      if (cheap && (states[cheap] || {}).state === 'on') chips.push(${chipHtml("102,187,106", "mdi:piggy-bank-outline", `'${T(l, "cheap_chip")}'`)});
      return chips.length ? '<div style="display:flex;flex-wrap:wrap;gap:8px">' + chips.join('') + '</div>' : '';` }));
  }
  const watch = [e.pi_0, e.data_source].filter(Boolean);
  if (watch.length) {
    cards.push(chipCard({ update: watch, visibility: [{ condition: "or", conditions: [
        ...(e.pi_0 ? [{ condition: "state", entity: e.pi_0, state: ["unavailable", "unknown"] }] : []),
        ...(e.data_source ? [{ condition: "state", entity: e.data_source, state: "polling" }] : [])] }],
      tap: advanced ? { action: "navigate", navigation_path: `[[[ return '/' + window.location.pathname.split('/')[1] + '/${advanced}'; ]]]` }
        : { action: "none" }, htmlJs: `
      const p = ${JSON.stringify(e.pi_0 || null)}, d = ${JSON.stringify(e.data_source || null)};
      const ps = p && states[p] ? states[p].state : 'unavailable';
      if (ps === 'unavailable' || ps === 'unknown') return ${chipHtml("239,83,80", "mdi:lan-disconnect", `'${T(l, "meter_down")}${advanced ? " ›" : ""}'`)};
      if (d && states[d] && states[d].attributes.stream_status === 'error')
        return ${chipHtml("255,179,0", "mdi:access-point-network-off", `'${T(l, "stream_down")}${advanced ? " ›" : ""}'`)};
      return '';` }));
  }
  return cards;
}

const CURRENCY = { EUR: "€", SEK: "kr", NOK: "kr", DKK: "kr", USD: "$", GBP: "£" };

// Power now and price now as glowing tiles: on the overview and on the cost tab.
function nowStats(m, e, l) {
  const pr = e.price_total || e.price_current;
  const P = m.pricing || { low: 10, high: 20 };
  const lo = Number(P.low) || 10, hi = Number(P.high) > lo ? Number(P.high) : lo * 2;
  const comma = comma_of(l);
  const money = `((v, u) => v.toFixed(2).replace('.', '${comma}') + ' ' + (${JSON.stringify(CURRENCY)}[u] || u || ''))`;
  const out = [];
  if (e.pi_0) out.push(luxStat({
    entity: e.pi_0, name: T(l, "power_now"), icon: "mdi:flash",
    valueJs: "parseFloat(entity.state) || 0",
    textJs: `((parseFloat(entity.state) || 0) / 1000).toFixed(2).replace('.', '${comma}') + ' kW'`,
    update: [e.pi_0, e.cost_today].filter(Boolean),
    subJs: e.cost_today ? `(() => { const s = states['${e.cost_today}']; const v = s ? parseFloat(s.state) : NaN; ` +
      `return Number.isNaN(v) ? '' : ${money}(v, s.attributes.unit_of_measurement) + ' ${T(l, "today_w")}'; })()` : null,
    zones: [[1500, "102,187,106"], [5000, "255,179,0"], [1e12, "239,83,80"]] }));
  if (pr) out.push(luxStat({
    entity: pr, name: T(l, "price_now"), icon: "mdi:cash",
    valueJs: "parseFloat(entity.state) || 0",
    textJs: `(parseFloat(entity.state) || 0).toFixed(1).replace('.', '${comma}') + ' c'`,
    subJs: P.tariffs ? `(${JSON.stringify(tariffNames(l))}[entity.attributes.tariff] || '') + ' · ' + (entity.attributes.unit_of_measurement || '')`
      : "entity.attributes.unit_of_measurement || ''",
    zones: [[lo, "102,187,106"], [hi, "255,179,0"], [1e12, "239,83,80"]] }));
  return out;
}

// The cost tab, built from cost_view.js: heading, period picker, the total for the period, now,
// charts that follow the picker, history last. The period options are the same keys in every
// language; what is shown is translated.
function costTab(m, e, l, lux, apex, hass) {
  if (!e.cost_period || !e.cost_today) return null;
  const sel = e.cost_period;
  // the period options are the keys the period sensors end with (cost_today, kwh_24h, ...)
  const by = (prefix) => Object.fromEntries(COST_PERIODS.map((p) => [p, e[`${prefix}_${p}`]]).filter(([, id]) => id));
  const values = by("cost"), subs = by("kwh");
  const unit = ((hass.states[e.cost_today] || {}).attributes || {}).unit_of_measurement;
  const texts = {
    options: Object.fromEntries(COST_PERIODS.map((p) => [p, T(l, `cp_${p}`)])),
    titles: Object.fromEntries(COST_PERIODS.map((p) => [p, T(l, `cpt_${p}`)])),
    suffix: Object.fromEntries(COST_PERIODS.map((p) => [p, T(l, `cp_${p}`).toLowerCase()])),
    collecting: T(l, "cost_collecting"), history: T(l, "cost_history"), comma: comma_of(l),
  };
  const pr = e.price_total || e.price_current;
  const bars = (period, days, text) => e.cost_today ? [{ type: "heading", heading: text, heading_style: "subtitle" },
    { type: "statistics-graph", hide_legend: true,
    entities: [{ entity: e.cost_today, name: T(l, "cost_tab") }], stat_types: ["change"], period, days_to_show: days,
    chart_type: "bar", grid_options: { columns: "full", rows: "auto" } }] : [];
  const title = T(l, "cost_tab");
  if (!(lux && apex)) {
    // Built-in cards in the same order: heading, picker, the total, now, a graph that follows the picker.
    const when = (p, card) => ({ type: "conditional", conditions: [{ condition: "state", entity: sel, state: p }], card });
    const days = { today: 1, "24h": 1, "7d": 7, month: 31, year: 365 };
    return { title, path: "cost", type: "sections", max_columns: 2, sections: [
      { type: "grid", cards: [
        { type: "heading", heading: title, heading_style: "title", icon: "mdi:cash-multiple" },
        full({ type: "tile", entity: sel, name: T(l, "cost_period"), features: [{ type: "select-options" }], features_position: "bottom" }),
        ...COST_PERIODS.filter((p) => values[p]).map((p) => when(p, full({ type: "tile", entity: values[p], name: `${title} · ${texts.options[p]}` }))),
        ...COST_PERIODS.filter((p) => subs[p]).map((p) => when(p, full({ type: "tile", entity: subs[p], name: texts.options[p] }))),
        ...(e.pi_0 ? [{ type: "tile", entity: e.pi_0, name: T(l, "power_now") }] : []),
        ...(pr ? [{ type: "tile", entity: pr, name: T(l, "price_now") }] : [])] },
      ...(e.pi_0 ? [{ type: "grid", cards: [
        { type: "heading", heading: T(l, "cost_charts"), heading_style: "title", icon: "mdi:chart-line" },
        ...COST_PERIODS.map((p) => when(p, full({ type: "statistics-graph", entities: [e.pi_0, ...(pr ? [pr] : [])], stat_types: ["mean"],
          period: days[p] > 7 ? "day" : "hour", days_to_show: days[p], hide_legend: false })))] }] : [])] };
  }
  const phases = [e.pi_1, e.pi_2, e.pi_3].filter(Boolean);
  const PH = ["#42a5f5", "#ffa726", "#66bb6a"];
  const charts = [];
  if (e.pi_0) charts.push({ kind: "live", title: pr ? T(l, "price_power_t") : T(l, "power_now"), chart: {
    apex_config: { chart: { height: 240 }, legend: { show: true } },
    series: [
      { entity: e.pi_0, name: T(l, "power_now"), type: "area", color: "#ffa726", opacity: 0.25, stroke_width: 2, yaxis_id: "w", extend_to: false, show: { legend_value: false } },
      ...(pr ? [{ entity: pr, name: T(l, "price_now"), type: "line", curve: "stepline", color: "#42a5f5", stroke_width: 2, yaxis_id: "c", extend_to: false, show: { legend_value: false } }] : [])],
    yaxis: [{ id: "w", min: 0, decimals: 0, apex_config: { tickAmount: 4, title: { text: "W" } } },
      ...(pr ? [{ id: "c", min: 0, decimals: 1, opposite: true, apex_config: { tickAmount: 4, title: { text: T(l, "price_axis") } } }] : [])] } });
  if (phases.length === 3) charts.push({ kind: "live", title: T(l, "power_per_phase"), chart: {
    stacked: true, apex_config: { chart: { height: 220 }, legend: { show: true } },
    series: phases.map((id, i) => ({ entity: id, name: `L${i + 1}`, type: "area", color: PH[i], opacity: 0.35, stroke_width: 1.5, extend_to: false, show: { legend_value: false } })),
    yaxis: [{ min: 0, decimals: 0, apex_config: { tickAmount: 4, title: { text: "W" } } }] } });
  const now = nowStats(m, e, l);
  const view = costView({ title, path: "cost", periodEntity: sel, texts, chartsHeading: T(l, "cost_charts"),
    hero: { title: T(l, "cost_total"), values, subs, unit: CURRENCY[unit] || unit || "€" },
    now: now.length ? [full({ type: "grid", columns: now.length, square: false, cards: now })] : [],
    charts });
  delete view.icon;                     // the other tabs of this dashboard show their names
  return view;
}

// The alarms of the meter: shown on the Overview only while one is on, and set on the Settings tab.
function alarmCards(e, l) {
  const one = (id, key, descJs) => id ? [{ type: "conditional", conditions: [{ condition: "state", entity: id, state: "on" }],
    card: luxButton({ entity: id, icon: key === "al_fuse" ? "mdi:fuse-alert" : "mdi:chart-bell-curve-cumulative", rgb: "239,83,80",
      nameJs: `${JSON.stringify(T(l, key) + ": ")} + (entity.attributes.level === 'alarm' ? ${JSON.stringify(T(l, "al_alarm"))} : ${JSON.stringify(T(l, "al_warning"))})`,
      desc: `[[[ ${descJs} ]]]`, tap_action: { action: "more-info" } }) }] : [];
  return [...one(e.alarm_fuse, "al_fuse", `const a = entity.attributes; return a.phase_a + ' A ' + ${JSON.stringify(T(l, "al_of"))} + ' ' + a.fuse_a + ' A (' + a.percent + ' %)';`),
    ...one(e.alarm_effect, "al_effect", `const a = entity.attributes; return ${JSON.stringify(T(l, "al_proj") + " ")} + (a.projected_w / 1000).toFixed(1) + ' kW, ' + ${JSON.stringify(T(l, "al_limit").toLowerCase() + " ")} + (a.limit_w / 1000).toFixed(1) + ' kW';`)];
}

function overview(m, e, l, lux, apex, fuse, hass, advanced) {
  const pr = e.price_total || e.price_current;     // the total price from 1.11.0
  const P = m.pricing || { low: 10, high: 20 };
  const lo = Number(P.low) || 10, hi = Number(P.high) > lo ? Number(P.high) : lo * 2;
  const money = `((v, u) => v.toFixed(2).replace('.', '${comma_of(l)}') + ' ' + (${JSON.stringify(CURRENCY)}[u] || u || ''))`;
  const phases = [e.i_0, e.i_1, e.i_2].filter(Boolean);
  const comma = l === "en" ? "." : ",";
  const top = lux ? [...alarmCards(e, l), ...statusChips(m, e, l, hass, advanced)] : [];  // across the whole width
  const cards = [];
  if (lux) {
    const hero = [];
    hero.push(...nowStats(m, e, l));
    if (phases.length) {
      const max = `Math.max(...${JSON.stringify(phases)}.map(id => parseFloat((states[id] || {}).state) || 0))`;
      hero.push(luxStat({
        entity: phases[0], name: T(l, "phase_max"), icon: "mdi:sine-wave", update: phases,
        valueJs: `${max} / ${fuse}`,
        textJs: `${max}.toFixed(1).replace('.', '${comma}') + ' A'`,
        subJs: `'${T(l, "max")} ${fuse} A'`,
        zones: [[0.64, "102,187,106"], [0.9, "255,179,0"], [1e12, "239,83,80"]] }));
    }
    top.push(full({ type: "grid", columns: hero.length, square: false, cards: hero }));
  } else {
    const hero = [];
    if (e.pi_0) hero.push({ type: "gauge", entity: e.pi_0, name: T(l, "power_now"), min: 0, max: 11000, needle: true,
      segments: [{ from: 0, color: "#66bb6a" }, { from: 1500, color: "#ffa726" }, { from: 5000, color: "#ef5350" }] });
    if (pr) hero.push({ type: "gauge", entity: pr, name: T(l, "price_now"), min: 0, max: hi * 2, needle: true,
      segments: [{ from: 0, color: "#66bb6a" }, { from: lo, color: "#ffa726" }, { from: hi, color: "#ef5350" }] });
    if (hero.length) top.push(full(grid2(hero)));
    const costs = [e.cost_today && { type: "tile", entity: e.cost_today, name: T(l, "cost_today") },
      e.cost_month && { type: "tile", entity: e.cost_month, name: T(l, "cost_month") }].filter(Boolean);
    if (costs.length) top.push(full(grid2(costs)));
  }
  if (phases.length) {
    cards.push(heading(T(l, "phases"), "mdi:sine-wave"));
    cards.push(full(grid3(phases.map((id, i) => ({
      type: "gauge", entity: id, name: `L${i + 1}`, min: 0, max: fuse, needle: true,
      segments: [{ from: 0, color: "#66bb6a" }, { from: Math.round(fuse * 0.64), color: "#ffa726" },
        { from: Math.round(fuse * 0.9), color: "#ef5350" }] })))));
  }
  const charts = [];
  if (apex && pr && e.pi_0) {
    charts.push(heading(T(l, "price_power"), "mdi:chart-line"));
    charts.push(full({
      type: "custom:apexcharts-card", graph_span: "24h", span: { start: "day" },
      experimental: { color_threshold: true },
      header: { show: false },
      now: { show: true, color: "#ffd54f", label: "" },
      apex_config: { legend: { show: true }, chart: { height: 230 } },
      yaxis: [{ id: "p", min: 0, decimals: 1, apex_config: { tickAmount: 4, title: { text: T(l, "kw_axis") } } },
        { id: "c", min: 0, opposite: true, decimals: 0, apex_config: { tickAmount: 4, title: { text: T(l, "price_axis") } } }],
      series: [
        { entity: e.pi_0, name: T(l, "power_now"), unit: "kW", yaxis_id: "p", show: { legend_value: false }, type: "area", curve: "smooth", color: "#ffb300",
          opacity: 0.25, stroke_width: 1.8, extend_to: false, transform: "return x / 1000;", group_by: { func: "avg", duration: "5min" } },
        { entity: pr, name: T(l, "price_now"), unit: "c/kWh", yaxis_id: "c", show: { legend_value: false }, type: "line", curve: "stepline", color: priceColor(hass, pr, lo, hi),
          stroke_width: 2, extend_to: false,
          data_generator: "return (entity.attributes.prices || []).map(p => [p[0], Number(p[1])]);",
          color_threshold: [{ value: 0, color: "#66bb6a" }, { value: lo, color: "#ffa726" }, { value: hi, color: "#ef5350" }] },
      ] }));
  } else if (e.pi_0) {
    charts.push(heading(T(l, "power_24h"), "mdi:chart-line"));
    charts.push(full({ type: "history-graph", hours_to_show: 24,
      entities: [{ entity: e.pi_0, name: T(l, "power_now") }, ...(pr ? [{ entity: pr, name: T(l, "price_now") }] : [])] }));
  }
  const days = e.ic ? [heading(T(l, "per_day"), "mdi:chart-bar"), full({ type: "statistics-graph", hide_legend: true,
    entities: [{ entity: e.ic, name: T(l, "per_day") }],
    stat_types: ["change"], period: "day", days_to_show: 7, chart_type: "bar" })] : [];
  return { title: T(l, "overview"), path: "overview", type: "sections", max_columns: 2,
    sections: [
      ...(top.length ? [{ type: "grid", column_span: 2, cards: top }] : []),
      ...(charts.length ? [{ type: "grid", cards: charts }] : []),
      ...(cards.length || days.length ? [{ type: "grid", cards: [...cards, ...days] }] : [])] };
}

// Names of recognised appliances are shown in the dashboard's language, whatever Home Assistant's own is.
const LOC_KEY = "__cozifyHanDevNames";
const locName = (n) => ((typeof window !== "undefined" && window[LOC_KEY]) || {})[n] || n;
function setLocNames(meters, l) {
  const map = {};
  meters.forEach((m) => (m.seed_names || []).forEach((names) => {
    const mine = names[l] || names.en;
    Object.values(names).forEach((other) => { if (other !== mine) map[other] = mine; });
  }));
  window[LOC_KEY] = map;
}

function shortName(hass, id) {
  const st = hass.states[id];
  const n = String((st && st.attributes.friendly_name) || id);
  const ent = (hass.entities || {})[id];
  const dev = ent && (hass.devices || {})[ent.device_id];
  const dn = dev ? (dev.name_by_user || dev.name || "") : "";
  return locName(dn && n.startsWith(dn) ? n.slice(dn.length).trim() || n : n);
}

const FLOW_COLORS = ["#ffb300", "#4fc3f7", "#ff7043", "#66bb6a", "#ab47bc", "#26a69a", "#ec407a", "#9ccc65"];

// Today's consumption split into appliances and the rest: a sankey chart when that card is
// installed, glowing bars otherwise.
function todayFlow(m, e, l, hass, lux, sankey) {
  if (!e.nilm_today) return [];
  // The period is picked with three small buttons beside the heading (same row: the view gets no longer).
  const sel = lux ? e.nilm_period : null;
  const PER = [["today", T(l, "flow_total")], ["week", T(l, "flow_week")], ["month", T(l, "flow_month")]];
  const pill = ([key, text]) => ({
    type: "custom:button-card", name: text, show_icon: false, triggers_update: [sel],
    tap_action: { action: "perform-action", perform_action: "select.select_option", target: { entity_id: sel }, data: { option: key } },
    styles: {
      card: [{ padding: "5px 2px" }, { "border-radius": "12px" },
        { background: `[[[ return states['${sel}'] && states['${sel}'].state === '${key}' ? 'linear-gradient(135deg, rgba(255,213,79,0.38), rgba(255,213,79,0.10))' : 'rgba(255,255,255,0.04)'; ]]]` },
        { border: `[[[ return states['${sel}'] && states['${sel}'].state === '${key}' ? '1px solid rgba(255,213,79,0.8)' : '1px solid rgba(255,255,255,0.10)'; ]]]` },
        { "box-shadow": `[[[ return states['${sel}'] && states['${sel}'].state === '${key}' ? '0 0 12px rgba(255,213,79,0.45)' : 'none'; ]]]` }],
      name: [{ "font-size": "12px" }, { "font-weight": "600" }, { "white-space": "nowrap" },
        { color: `[[[ return states['${sel}'] && states['${sel}'].state === '${key}' ? '#ffd54f' : 'var(--secondary-text-color)'; ]]]` }],
    } });
  const head = sel
    ? [{ ...heading(T(l, "flow_title"), "mdi:chart-sankey"), grid_options: { columns: 6, rows: "auto" } },
      { type: "grid", columns: 3, square: false, cards: PER.map(pill), grid_options: { columns: 6, rows: "auto" } }]
    : [heading(T(l, "today_flow"), "mdi:chart-sankey")];
  const ATTR = { today: "energy_today_kwh", week: "energy_week_kwh", month: "energy_month_kwh" };
  const chart = (key, text) => full({
    type: "custom:sankey-chart", show_names: true, show_icons: false, height: 260, round: 1, wide: true,
    unit_prefix: "k", energy_date_selection: false, min_state: 0.01,
    sections: [
      { entities: [{ entity_id: e.nilm_today, name: text, color: "#ffd54f",
        ...(key === "today" ? {} : { attribute: `${key}_total_kwh`, unit_of_measurement: "kWh" }),
        children: [...m.appliances, ...(e.nilm_base ? [e.nilm_base] : []), "cozify_han_unknown"] }] },
      { entities: [
        ...m.appliances.map((id, i) => ({ entity_id: id, attribute: ATTR[key], unit_of_measurement: "kWh",
          name: shortName(hass, id) + guessMark(hass, id), color: FLOW_COLORS[i % FLOW_COLORS.length] })),
        ...(e.nilm_base ? [{ entity_id: e.nilm_base, attribute: ATTR[key], unit_of_measurement: "kWh",
          name: T(l, "flow_base"), color: "#5c6bc0" }] : []),
        { entity_id: "cozify_han_unknown", type: "remaining_parent_state", name: T(l, "flow_unknown"), color: "#78909c" }] },
    ] });
  if (sankey && m.appliances.length) {
    if (!sel) return [...head, chart("today", T(l, "flow_total"))];
    return [...head, ...PER.map(([key, text]) => ({ type: "conditional", grid_options: { columns: "full", rows: "auto" },
      conditions: [{ condition: "state", entity: sel, state: key }], card: chart(key, text) }))];
  }
  if (!lux) return [...head, full({ type: "entities", entities: [{ entity: e.nilm_today, name: T(l, "flow_total") }] })];
  const comma = l === "en" ? "." : ",";
  return [...head, luxPanel({ entity: e.nilm_today, update: [e.nilm_today, ...(sel ? [sel] : [])], rgbJs: "AMBER", htmlJs: `
    const per = ${sel ? `(states['${sel}'] || {}).state` : "'today'"};
    const P = per === 'week' || per === 'month' ? (entity.attributes[per] || {}) : null;
    const a = P ? { ...entity.attributes, base_kwh: P.base_kwh, base_w: null, known_kwh: (P.appliances || []).reduce((x, r) => x + r.kwh, 0),
      unknown_kwh: Math.max(0, (P.total_kwh || 0) - (P.base_kwh || 0) - (P.appliances || []).reduce((x, r) => x + r.kwh, 0)) } : entity.attributes;
    const rows = P ? (P.appliances || []) : (a.appliances || []), total = P ? (P.total_kwh || 0) : (Number(entity.state) || 0);
    if (!total) return muted('${T(l, "flow_none")}');
    const C = ${JSON.stringify(FLOW_COLORS)}, UNK = '#78909c';
    const n = (v, d) => Number(v).toFixed(d).replace('.', '${comma}');
    const cur = ${JSON.stringify(CURRENCY)}[a.currency] || a.currency || '';
    const safe = (t) => String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;');
    const parts = rows.map((r, i) => ({ name: safe(loc(r.name)), kwh: r.kwh, cost: r.cost, c: C[i % C.length] }));
    if (a.base_kwh >= 0.01) parts.push({ name: '${T(l, "flow_base")}' + (a.base_w ? ' (' + a.base_w + ' W)' : ''), kwh: a.base_kwh, c: '#5c6bc0' });
    if (a.unknown_kwh >= 0.01) parts.push({ name: '${T(l, "flow_unknown")}', kwh: a.unknown_kwh, c: UNK });
    const pct = (v) => Math.max(0, Math.min(100, v / total * 100));
    const bar = '<div style="display:flex;height:16px;border-radius:8px;overflow:hidden;margin:8px 0 10px;background:rgba(255,255,255,0.06)">' +
      parts.map((x) => '<div style="width:' + pct(x.kwh) + '%;background:' + x.c + ';box-shadow:0 0 8px ' + x.c + '"></div>').join('') + '</div>';
    const row = (x) => '<div style="padding:5px 0;border-bottom:1px solid rgba(255,255,255,0.06)">' +
      '<div style="display:flex;justify-content:space-between;gap:10px"><span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' +
      '<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:' + x.c + ';box-shadow:0 0 6px ' + x.c + ';margin-right:8px"></span>' + x.name + '</span>' +
      '<b style="white-space:nowrap">' + n(x.kwh, 1) + ' kWh' + (x.cost >= 0.005 ? ' · ' + n(x.cost, 2) + ' ' + cur : '') + '</b></div>' +
      '<div style="height:4px;border-radius:2px;margin-top:4px;width:' + Math.max(2, pct(x.kwh)) + '%;background:' + x.c + ';opacity:0.85"></div></div>';
    return '<div style="display:flex;justify-content:space-between;align-items:baseline">' +
      '<span style="font-size:26px;font-weight:300">' + n(total, 1) + ' kWh</span>' +
      muted(Math.round(pct(a.known_kwh)) + ' % ${T(l, "flow_known")}') + '</div>' + bar + parts.map(row).join('');` })];
}

const guessMark = (hass, id) => (((hass.states[id] || {}).attributes || {}).source === "recognised" ? " ?" : "");

// The last 7 days and this month per appliance, as one compact table.
function periodPanel(e, l) {
  if (!e.nilm_today) return [];
  const comma = l === "en" ? "." : ",";
  return [heading(T(l, "period_title"), "mdi:calendar-range"), luxPanel({ entity: e.nilm_today, update: [e.nilm_today], rgbJs: "BLUE", htmlJs: `
    const a = entity.attributes, w = a.week, mo = a.month;
    if (!w || !mo || !(mo.total_kwh > 0)) return muted('${T(l, "p_none")}');
    const safe = (t) => String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;');
    const n = (v) => (v == null ? '–' : Number(v).toFixed(1).replace('.', '${comma}'));
    const cur = ${JSON.stringify(CURRENCY)}[a.currency] || a.currency || '';
    const names = [...new Set([...mo.appliances, ...w.appliances].map((r) => r.name))];
    const get = (p, name) => (p.appliances.find((r) => r.name === name) || {});
    const row = (name, wk, m, cost, bold) => '<tr style="' + (bold ? 'font-weight:600;' : '') + '"><td style="padding:4px 6px 4px 0;overflow-wrap:anywhere">' + name +
      '</td><td style="text-align:right;white-space:nowrap;padding:4px 6px">' + wk + '</td><td style="text-align:right;white-space:nowrap;padding:4px 0 4px 6px">' + m +
      (cost ? '<br>' + muted(cost) : '') + '</td></tr>';
    const money = (c) => (c >= 0.005 ? Number(c).toFixed(2).replace('.', '${comma}') + ' ' + cur : '');
    let rest = (p) => Math.max(0, p.total_kwh - p.base_kwh - p.appliances.reduce((x, r) => x + r.kwh, 0));
    return '<table style="width:100%;border-collapse:collapse;font-size:14px"><tr style="color:var(--secondary-text-color);font-size:12px"><td></td>' +
      '<td style="text-align:right;padding:0 6px">${T(l, "p_week")} kWh</td><td style="text-align:right">${T(l, "p_month")} kWh</td></tr>' +
      names.map((x) => row(safe(loc(x)), n(get(w, x).kwh), n(get(mo, x).kwh), money(get(mo, x).cost))).join('') +
      row('${T(l, "flow_base")}', n(w.base_kwh), n(mo.base_kwh)) + row('${T(l, "flow_unknown")}', n(rest(w)), n(rest(mo))) +
      row('${T(l, "per_total")}', n(w.total_kwh), n(mo.total_kwh), '', true) + '</table>';` })];
}

// The appliance tapped: consumption and cost now, today, 7 days and this month, and its corrections.
function detailSection(e, l) {
  if (!e.nilm_edit) return [];
  const comma = l === "en" ? "." : ",";
  const press = (id, confirmation) => ({ action: "perform-action", perform_action: "button.press", target: { entity_id: id },
    ...(confirmation ? { confirmation: { text: confirmation } } : {}) });
  const picked = { condition: "state", entity: e.nilm_edit, state_not: "–" };
  const cards = [{ type: "conditional", conditions: [{ condition: "state", entity: e.nilm_edit, state: "–" }],
    card: { type: "markdown", content: T(l, "d_tap") } },
  { type: "conditional", conditions: [picked], card: luxPanel({ entity: e.nilm_edit, update: [e.nilm_edit], rgbJs: "BLUE", htmlJs: `
    const a = entity.attributes, cur = ${JSON.stringify(CURRENCY)}[a.currency] || a.currency || '';
    const n = (v, d) => Number(v).toFixed(d).replace('.', '${comma}');
    const safe = (t) => String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;');
    const use = (k, c) => (k == null ? '–' : n(k, k < 10 ? 2 : 1) + ' kWh') + (c >= 0.005 ? ' · ' + n(c, 2) + ' ' + cur : '');
    const src = a.source === 'measured' ? '${T(l, "d_measured")}' : a.source === 'derived' ? '${T(l, "d_derived")}' : a.source === 'named' ? '${T(l, "d_named")}' : '${T(l, "d_guess")}';
    const hm = (t) => { if (!t) return ''; const d = new Date(t * 1000), p = (x) => String(x).padStart(2, '0'); return p(d.getHours()) + ':' + p(d.getMinutes()); };
    const now = a.running ? (a.power_w >= 100 ? n(a.power_w / 1000, 1) + ' kW' : '${T(l, "running_w")}') : '${T(l, "off_w")}';
    let out = '<div style="display:flex;justify-content:space-between;align-items:baseline;gap:8px"><b style="font-size:18px;overflow-wrap:anywhere">' +
      safe(loc(entity.state)) + (a.source === 'recognised' ? ' ?' : '') + '</b>' + muted(src) + '</div>';
    out += line(a.running ? AMBER : GREY, '${T(l, "d_now")}', now);
    // how it is used: what a person recognises the appliance by
    const u = a.pattern, span = (m) => (m >= 90 ? n(m / 60, 1) + ' ${T(l, "u_h")}' : Math.round(m) + ' ${T(l, "u_min")}');
    const day = (t) => { const d = new Date(t * 1000); return d.getDate() + '.' + (d.getMonth() + 1) + '. ' + hm(t); };
    out += '<div style="padding:8px 0 2px;font-weight:600">${T(l, "u_title")}</div>';
    if (!u) out += muted('${T(l, "u_none")}');
    else {
      const bits = [];
      let first = (u.per_day >= 1 ? '${T(l, "u_runs")}'.replace('{0}', n(u.per_day, u.per_day < 10 ? 1 : 0)) : '${T(l, "u_runs_rare")}'.replace('{0}', u.runs));
      if (u.every_min) first += ', ' + '${T(l, "u_every")}'.replace('{0}', span(u.every_min));
      if (u.minutes) first += ', ' + '${T(l, "u_len")}'.replace('{0}', span(u.minutes));
      bits.push(first + '.');
      const shape = [];
      if (u.power_w) shape.push('${T(l, "u_power")}'.replace('{0}', u.power_w >= 1000 ? n(u.power_w / 1000, 1) + ' kW' : u.power_w + ' W'));
      if (u.phases) shape.push(u.phases === 1 ? '${T(l, "u_phase1")}' : '${T(l, "u_phaseN")}'.replace('{0}', u.phases));
      if (u.instant != null) shape.push(u.instant ? '${T(l, "u_instant")}' : '${T(l, "u_ramps")}');
      if (u.resistive != null) shape.push(u.resistive ? '${T(l, "u_resistive")}' : '${T(l, "u_motor")}');
      if (shape.length) bits.push(shape.join(', ').replace(/^./, (c) => c.toUpperCase()) + '.');
      if (u.part) bits.push('${T(l, "u_part_night")}|${T(l, "u_part_morning")}|${T(l, "u_part_day")}|${T(l, "u_part_evening")}'.split('|')[['night', 'morning', 'day', 'evening'].indexOf(u.part)].replace(/^./, (c) => c.toUpperCase()) + '.');
      out += '<div style="line-height:1.5">' + bits.join(' ') + '</div>';
      if ((u.last || []).length) out += '<div style="padding-top:4px">' + muted('${T(l, "u_last")}: ' + u.last.map(day).join(' · ')) + '</div>';
    }
    out += '<div style="padding-top:8px">' + muted('${T(l, "u_use")}: ${T(l, "d_today")} ' + use(a.today_kwh, a.today_cost) +
      ' · ${T(l, "d_week")} ' + use(a.week_kwh, a.week_cost) + ' · ${T(l, "d_month")} ' + use(a.month_kwh, a.month_cost)) + '</div>';
    return out;` }) }];
  if (e.nilm_rename) {
    const src = `(states['${e.nilm_edit}'] ? states['${e.nilm_edit}'].attributes.source : null)`;
    const only = (card, when) => { card.triggers_update = [e.nilm_edit];
      card.styles.card.push({ display: `[[[ return ${when} ? 'block' : 'none'; ]]]` }); return card; };
    const mine = `(${src} === 'named' || ${src} === 'recognised')`;       // not measured by a device
    cards.push({ type: "conditional", conditions: [picked], card: { type: "vertical-stack", cards: [
      only(luxButton({ name: T(l, "fix_confirm"), icon: "mdi:check-decagram", rgb: "102,187,106", tap_action: press(e.nilm_confirm) }), `${src} === 'recognised'`),
      ...(e.nilm_edit_name ? [{ type: "conditional", conditions: [{ condition: "state", entity: e.nilm_edit_name, state_not: "unavailable" }],
        card: { type: "entities", show_header_toggle: false, entities: [{ entity: e.nilm_edit_name, name: T(l, "fix_new") }] } }] : []),
      // make and model can be added to every appliance, also one that cannot be renamed (seen in its own temperature)
      ...(e.nilm_edit_make ? [{ type: "conditional", conditions: [{ condition: "state", entity: e.nilm_edit_make, state_not: "unavailable" }],
        card: { type: "entities", show_header_toggle: false, entities: [{ entity: e.nilm_edit_make, name: T(l, "fix_make") },
          ...(e.nilm_edit_model ? [{ entity: e.nilm_edit_model, name: T(l, "fix_model") }] : [])] } }] : []),
      ...(e.nilm_edit_type ? [{ type: "conditional", conditions: [{ condition: "state", entity: e.nilm_edit_type, state_not: "unavailable" }],
        card: { type: "entities", show_header_toggle: false, entities: [{ entity: e.nilm_edit_type, name: T(l, "fix_type") }] } }] : []),
      ...(e.nilm_edit_type && e.nilm_edit_type_custom ? [{ type: "conditional", conditions: [{ condition: "state", entity: e.nilm_edit_type, state: "other" }],
        card: { type: "entities", show_header_toggle: false, entities: [{ entity: e.nilm_edit_type_custom, name: T(l, "fix_type_custom") }] } }] : []),
      ...(e.nilm_edit_make ? [full({ type: "markdown", text_only: true, content: `<font color="gray">${T(l, "fix_hint")}</font>` })] : []),
      { type: "grid", columns: 2, square: false, cards: [
        only(luxButton({ name: T(l, "fix_rename"), icon: "mdi:rename", rgb: "77,182,172", tap_action: press(e.nilm_rename) }), `(${mine} || ${src} === 'measured' || ${src} === 'derived')`),
        only(luxButton({ name: T(l, "fix_remove"), icon: "mdi:delete-outline", rgb: "239,83,80", tap_action: press(e.nilm_forget, T(l, "fix_remove_q")) }), `${src} === 'named'`),
        only(luxButton({ name: T(l, "fix_wrong"), icon: "mdi:close-octagon-outline", rgb: "239,83,80", tap_action: press(e.nilm_forget, T(l, "fix_wrong_q")) }), `${src} === 'recognised'`)] }] } });
  }
  return cards;
}

function luxAppliancesView(m, e, l, hass, sankey) {
  const sections = [];
  const comma = l === "en" ? "." : ",";
  const named = m.appliances.length
    ? m.appliances.map((id) => {
      const own = ((hass.states[id] || {}).attributes || {}).appliance;
      const tile = luxTile({
        entity: id, name: shortName(hass, id),
        rgbJs: "(['heating', 'sauna'].includes(entity.attributes.category) ? '255,112,67' : '255,179,0')",
        onJs: "entity.state === 'on'",
        tap: own && e.nilm_edit ? { action: "perform-action", perform_action: "select.select_option",
          target: { entity_id: e.nilm_edit }, data: { option: own } } : undefined,
        update: [id, ...(e.nilm_edit ? [e.nilm_edit] : [])],
        // first line: what it does now or used today; second line, smaller: the cost
        stJs: `(() => { const a = entity.attributes; const kwh = Number(a.energy_today_kwh) || 0; const c = Number(a.cost_today);
          const small = (t) => '<br><span style="font-size:12px;font-weight:400;color:var(--secondary-text-color)">' + t + '</span>';
          const cost = c >= 0.005 ? c.toFixed(2).replace('.', '${comma}') + ' ' + (${JSON.stringify(CURRENCY)}[a.currency] || a.currency || '') : '';
          const used = kwh > 0.05 ? kwh.toFixed(1).replace('.', '${comma}') + ' kWh' : '';
          if (entity.state === 'on') return (a.power_w >= 100 ? (a.power_w / 1000).toFixed(1).replace('.', '${comma}') + ' kW' : '${T(l, "running_w")}') +
            small([used, cost].filter(Boolean).join(' · ') || '${T(l, "today_w")}');
          return used ? used + small(cost || '${T(l, "today_w")}') : '${T(l, "off_w")}'; })()` });
      tile.name = `[[[ return ${ESC_JS}(${JSON.stringify(shortName(hass, id))}) + (entity && entity.attributes.source === 'recognised' ? ' ?' : ''); ]]]`;
      if (e.nilm_edit && own) tile.styles.card.push({ outline: `[[[ return states['${e.nilm_edit}'] && states['${e.nilm_edit}'].state === ${JSON.stringify(own)} ? '2px solid rgba(100,181,246,0.9)' : 'none'; ]]]` });
      return tile;
    })
    : [{ type: "markdown", content: T(l, "none_named") }];
  // an invitation while the user has not joined the shared library: one tap, and it goes away
  const invite = e.setting_share ? [{ type: "conditional", conditions: [{ condition: "state", entity: e.setting_share, state: "off" }],
    card: luxButton({ entity: e.setting_share, icon: "mdi:hand-heart-outline", rgb: "255,171,64", name: T(l, "invite_title"),
      desc: T(l, "invite_text"), tap_action: { action: "toggle" } }) }] : [];
  sections.push({ type: "grid", cards: [...invite, heading(T(l, "running"), "mdi:home-lightning-bolt"), ...named, ...detailSection(e, l)] });
  const flow = todayFlow(m, e, l, hass, true, sankey);
  if (flow.length) sections.push({ type: "grid", cards: flow });

  const naming = [];
  if (e.nilm_pick && e.nilm_unknown) {
    const s = e.nilm_status, pick = e.nilm_pick;
    naming.push(heading(T(l, "q_title"), "mdi:help-circle-outline"));
    // a calm blue frame while a question is open (the amber is kept for warnings), green when all is answered
    const eventPanel = (inside) => luxPanel({ entity: pick, update: [e.nilm_unknown, pick, s].filter(Boolean), inside,
      rgbJs: `(entity.attributes.cycle_id != null ? BLUE : GREEN)`, htmlJs: `
      const x = entity.attributes;
      const small = ${s ? `at('${s}', 'unknown_small') || 0` : "0"};
      if (x.cycle_id == null) return '<b>✓ ${T(l, "q_done")}</b>';
      const d = new Date(x.start * 1000), now = new Date(), p = (n) => String(n).padStart(2, '0');
      const midnight = (t) => new Date(t.getFullYear(), t.getMonth(), t.getDate()).getTime();
      const age = Math.round((midnight(now) - midnight(d)) / 86400000);
      const day = age === 0 ? '${T(l, "q_today")}' : age === 1 ? '${T(l, "q_yesterday")}' : d.getDate() + '.' + (d.getMonth() + 1) + '.';
      const kw = (x.power_w / 1000).toFixed(1).replace('.', '${comma}');
      const mins = Math.max(1, Math.round(((x.end || x.start) - x.start) / 60));
      const ph = x.phases === 1 ? '${T(l, "q_phase1")}' : '${T(l, "q_phaseN")}'.replace('{0}', x.phases);
      return '<div style="font-size:16px;line-height:1.45">' + day + ' ' + p(d.getHours()) + ':' + p(d.getMinutes()) +
        ' ${T(l, "q_started")} <b style="font-size:20px">' + kw + ' kW</b> ${T(l, "q_for")} <b>' + mins + ' ${T(l, "q_min")}</b> ' + muted('(' + ph + ')') + '</div>' +
        (x.similar > 1 ? '<div style="padding-top:6px">' + muted('${T(l, "q_times")}'.replace('{0}', x.similar)) + '</div>' : '') +
        ((x.choices || []).length ? '<div style="padding-top:10px;font-weight:600">${T(l, "q_tap")}</div>' : '') +
        (x.waiting ? '<div style="padding-top:4px">' + muted('${T(l, "q_waiting")}'.replace('{0}', x.waiting)) + '</div>' : '');` });
    const press = (id) => ({ action: "perform-action", perform_action: "button.press", target: { entity_id: id } });
    const ask = { condition: "state", entity: pick, state_not: "–" };
    const choice = (i) => {
      const id = e["nilm_choice_" + (i + 1)];
      const has = `(states['${pick}'] && (states['${pick}'].attributes.choices || [])[${i}])`;
      const card = luxButton({ nameJs: `${ESC_JS}(((n) => (window.__cozifyHanDevNames || {})[n] || n)(${has} || ''))`, icon: "mdi:tag-check", rgb: "77,182,172", tap_action: press(id) });
      card.triggers_update = [pick];
      card.styles.card.push({ display: `[[[ return ${has} ? 'block' : 'none'; ]]]` });
      card.styles.name.push({ "white-space": "normal" }, { "text-align": "left" });
      return card;
    };
    const choices = [0, 1, 2].filter((i) => e["nilm_choice_" + (i + 1)]).map(choice);
    // one frame: the event, the answers, the two buttons and the free form belong together
    const inside = {};
    if (choices.length) inside.choices = { type: "grid", columns: 1, square: false, cards: choices };
    inside.actions = { type: "grid", columns: 2, square: false, cards: [
      ...(e.nilm_skip ? [luxButton({ name: T(l, "q_later"), icon: "mdi:clock-outline", rgb: "255,179,0", tap_action: press(e.nilm_skip) })] : []),
      luxButton({ name: T(l, "q_never"), icon: "mdi:eye-off", rgb: "144,164,174", tap_action: press(e.nilm_ignore) })] };
    // one compact list: label on the left, the field on the right
    inside.inputs = { type: "entities", show_header_toggle: false, state_color: false, entities: [
      { entity: e.nilm_name, name: T(l, "q_other") },
      ...(e.nilm_make ? [{ entity: e.nilm_make, name: T(l, "fix_make") }] : []),
      ...(e.nilm_model ? [{ entity: e.nilm_model, name: T(l, "fix_model") }] : []),
      ...(e.nilm_category ? [{ entity: e.nilm_category, name: T(l, "fix_type") }] : []),
      ...(e.nilm_category && e.nilm_type_custom ? [{ type: "conditional", conditions: [{ entity: e.nilm_category, state: "other" }, { entity: e.nilm_name, state_not: "" }],
        row: { entity: e.nilm_type_custom, name: T(l, "fix_type_custom") } }] : [])] };
    inside.save = { type: "conditional", conditions: [{ condition: "state", entity: e.nilm_name, state_not: "" }],
      card: luxButton({ name: T(l, "q_save"), icon: "mdi:content-save", rgb: "77,182,172", tap_action: press(e.nilm_label) }) };
    naming.push({ type: "conditional", conditions: [ask], card: eventPanel(inside) });
    naming.push({ type: "conditional", conditions: [{ condition: "state", entity: pick, state: "–" }], card: eventPanel() });
  }
  if (naming.length) sections.push({ type: "grid", cards: naming });
  const period = periodPanel(e, l);
  if (period.length) sections.push({ type: "grid", cards: period });
  return { title: T(l, "appliances"), path: "appliances", type: "sections", max_columns: 2, sections };
}

function appliancesView(m, e, l, lux, hass, sankey) {
  if (lux && m.learning) return luxAppliancesView(m, e, l, hass, sankey);
  const sections = [];
  if (!m.learning) {
    sections.push({ type: "grid", cards: [heading(T(l, "learning_off"), "mdi:brain"),
      { type: "markdown", content: T(l, m.learning_elsewhere ? "learning_elsewhere" : "learning_off_text") }] });
  } else {
    const named = m.appliances.length
      ? grid2(m.appliances.map((id) => lux ? { ...luxAppliance(id, l), name: shortName(hass, id) } : {
        type: "tile", entity: id, name: shortName(hass, id), vertical: true, state_content: ["state", "energy_today_kwh"] }))
      : { type: "markdown", content: T(l, "none_named") };
    sections.push({ type: "grid", cards: [heading(T(l, "running"), "mdi:home-lightning-bolt"), named] });

    const dc = l === "en" ? "." : ",";
    const list = e.nilm_unknown ? {
      type: "markdown",
      content: `{% set ev = state_attr('${e.nilm_unknown}', 'events') or [] %}{% if not ev %}${T(l, "no_unknown")}{% else %}` +
        `| # | ${T(l, "when")} | kW | ${T(l, "phase_short")} | ${T(l, "suggestion")} |\n|---:|---|---:|:---:|---|\n` +
        `{% for x in ev %}| {{ x.id }} | {{ (x.start | as_datetime | as_local).strftime('%-d.%-m %H:%M') }} | ` +
        `{{ ('%.1f' | format(x.power_w / 1000)) | replace('.', '${dc}') }} | {{ x.phases }} | {{ x.suggestion or '' }} |\n{% endfor %}{% endif %}`,
    } : null;
    const naming = [];
    if (e.nilm_pick) {
      naming.push(heading(T(l, "name_events"), "mdi:tag-text"));
      naming.push({ type: "markdown", content: T(l, "unknown_help") });
      naming.push({ type: "entities", show_header_toggle: false, entities: [
        { entity: e.nilm_pick, name: T(l, "pick") },
        { entity: e.nilm_name, name: T(l, "name") },
        { entity: e.nilm_category, name: T(l, "fix_type") },
        ...(e.nilm_type_custom ? [{ entity: e.nilm_type_custom, name: T(l, "fix_type_custom") }] : []),
        ...(e.nilm_make ? [{ entity: e.nilm_make, name: T(l, "fix_make") + " (" + T(l, "optional") + ")" }] : []),
        ...(e.nilm_model ? [{ entity: e.nilm_model, name: T(l, "fix_model") + " (" + T(l, "optional") + ")" }] : [])] });
      const press = (id) => ({ action: "perform-action", perform_action: "button.press", target: { entity_id: id } });
      naming.push(grid2(lux ? [
        luxButton({ name: T(l, "do_name"), icon: "mdi:tag-check", rgb: "77,182,172", tap_action: press(e.nilm_label) }),
        luxButton({ name: T(l, "do_ignore"), icon: "mdi:eye-off", rgb: "144,164,174", tap_action: press(e.nilm_ignore) }),
      ] : [
        { type: "tile", entity: e.nilm_label, name: T(l, "do_name"), icon: "mdi:tag-check", color: "teal", tap_action: press(e.nilm_label), hide_state: true },
        { type: "tile", entity: e.nilm_ignore, name: T(l, "do_ignore"), icon: "mdi:eye-off", color: "grey", tap_action: press(e.nilm_ignore), hide_state: true },
      ]));
    }
    if (list) naming.push(heading(T(l, "unknown"), "mdi:help-circle-outline"), list);
    sections.push({ type: "grid", cards: naming });
  }
  return { title: T(l, "appliances"), path: "appliances", type: "sections", max_columns: 2, sections };
}

// --- Technology and Diagnostics as glass panels with status dots (as on the Cozify Hub dashboard) ---
function techButtons(m, e, l) {
  const s = e.nilm_status;
  const buttons = [];
  if (m.host) buttons.push(luxButton({ name: T(l, "webui"), icon: "mdi:open-in-new", rgb: "100,181,246",
    tap_action: { action: "url", url_path: `http://${m.host}/ui` } }));
  if (m.learning) buttons.push(luxButton({
    name: T(l, "learn_history"), icon: "mdi:history", rgb: "255,179,0", entity: s,
    tap_action: { action: "perform-action", perform_action: `${DOMAIN}.learn_from_history`, data: { days: 7, entry_id: m.entry_id },
      confirmation: { text: T(l, "learn_confirm") } },
    nameJs: s ? `(entity && entity.attributes.history_running) ? '${T(l, "learning_running")} ' + entity.attributes.history_running.days_done + '/' + entity.attributes.history_running.days + ' ${T(l, "days")}' : '${T(l, "learn_history")}'` : null,
    busyJs: s ? "entity && entity.attributes.history_running" : null }));
  return buttons;
}

function luxTechView(m, e, l) {
  const comma = l === "en" ? "." : ",";
  const left = [heading(T(l, "integration"), "mdi:puzzle")];
  const buttons = techButtons(m, e, l);
  if (buttons.length) left.push(grid2(buttons));
  if (e.price_total) {
    const ids = [e.price_total, e.cost_today, e.cost_month, e.cheapest_period_start].filter(Boolean);
    const P = m.pricing || {};
    left.push(heading(T(l, "price_panel"), "mdi:cash-multiple"));
    left.push(luxPanel({ entity: e.price_total, update: ids, rgbJs: `(() => { const v = num(st('${e.price_total}')); return v === null ? GREY : v < ${Number(P.low) || 10} ? GREEN : v < ${Number(P.high) || 20} ? AMBER : RED; })()`, htmlJs: `
      const A = (states['${e.price_total}'] || {}).attributes || {};
      const TN = ${JSON.stringify(tariffNames(l))}; const CUR = ${JSON.stringify(CURRENCY)};
      const c = (v) => v === null || v === undefined ? '–' : Number(v).toFixed(2).replace('.', '${comma}') + ' c';
      const money = (id) => { const s = id && states[id]; const v = s ? parseFloat(s.state) : NaN;
        return Number.isNaN(v) ? '–' : v.toFixed(2).replace('.', '${comma}') + ' ' + (CUR[s.attributes.unit_of_measurement] || s.attributes.unit_of_measurement || ''); };
      let out = line(BLUE, '<b>${T(l, "p_total")}</b>', '<b>' + c(num(st('${e.price_total}'))) + '</b>');
      out += line(GREY, A.spot_pricing ? '${T(l, "p_spot")}' : '${T(l, "p_energy")}', c(A.energy));
      if (A.margin) out += line(GREY, '${T(l, "p_margin")}', c(A.margin));
      if (A.transfer) out += line(GREY, '${T(l, "p_transfer")}' + (A.tariff && A.tariff !== 'flat' ? ' · ' + (TN[A.tariff] || A.tariff) : ''), c(A.transfer));
      if (A.tax) out += line(GREY, '${T(l, "p_tax")}', c(A.tax));
      ${e.cost_today ? `out += line(AMBER, '${T(l, "cost_today")}', money('${e.cost_today}'));` : ""}
      ${e.cost_month ? `{ const f = at('${e.cost_month}', 'fixed_fees'); out += line(AMBER, '${T(l, "cost_month")}' + (f ? '<br>' + muted('${T(l, "fees_incl")} ' + Number(f).toFixed(2).replace('.', '${comma}')) : ''), money('${e.cost_month}')); }` : ""}
      ${e.cheapest_period_start ? `{ const s = st('${e.cheapest_period_start}'); const h = at('${e.cheapest_period_start}', 'hours');
        if (s && s !== 'unknown' && s !== 'unavailable') out += line(GREEN, '${T(l, "cheapest")}'.replace('{0}', h), when(s) + '<br>' + muted(c(at('${e.cheapest_period_start}', 'average_price')))); }` : ""}
      if (!A.configured) out += '<div style="padding-top:6px">' + muted('${T(l, "price_setup")}') + '</div>';
      return out;` }));
  }
  const d = e.data_source;
  if (m.sse && d) {
    const ST = Object.fromEntries(["connected", "unsupported", "error", "starting", "stopped"].map((k) => [k, T(l, "st_" + k)]));
    left.push(heading(T(l, "live"), "mdi:access-point-network"));
    left.push(luxPanel({ entity: d, update: [d], rgbJs: `({connected: GREEN, error: RED}[at('${d}', 'stream_status')] || AMBER)`, htmlJs: `
      const ST = ${JSON.stringify(ST)};
      const ss = at('${d}', 'stream_status');
      const src = st('${d}');
      let out = line(src === 'sse' ? GREEN : AMBER, '${T(l, "source")}', src === 'sse' ? '${T(l, "sse")}' : '${T(l, "polling")}');
      out += line(ss === 'connected' ? GREEN : ss === 'error' ? RED : AMBER, '${T(l, "stream_status")}', ST[ss] || ss || '–');
      out += line(GREY, '${T(l, "messages")}', at('${d}', 'stream_messages') ?? '–');
      out += line((at('${d}', 'reconnects') || 0) > 5 ? AMBER : GREY, '${T(l, "reconnects")}', at('${d}', 'reconnects') ?? 0);
      out += line(GREY, '${T(l, "last_message")}', when(at('${d}', 'last_stream_message')));
      const err = at('${d}', 'last_error'); if (err) out += line(RED, '${T(l, "last_error")}', escH(err));
      return out;` }));
    left.push(heading(T(l, "sse_or_polling"), "mdi:swap-horizontal"), { type: "history-graph", hours_to_show: 24, entities: [{ entity: d, name: T(l, "source") }] });
  }
  const right = [];
  const s = e.nilm_status;
  if (m.learning && s) {
    right.push(heading(T(l, "learning"), "mdi:brain"));
    right.push(luxPanel({ entity: s, update: [s], rgbJs: `(at('${s}', 'history_running') ? AMBER : BLUE)`, htmlJs: `
      const c = at('${s}', 'cycles') || {}, f = at('${s}', 'followed') || {}, h = at('${s}', 'last_history'), r = at('${s}', 'history_running');
      let out = line(c.new ? AMBER : GREEN, '${T(l, "unknown_cycles")}', c.new || 0);
      out += line(GREEN, '${T(l, "auto")}', c.auto || 0);
      out += line(GREEN, '${T(l, "labelled")}', c.labelled || 0);
      if (c.masked) out += line(GREY, '${T(l, "masked")}', c.masked);
      out += line(GREY, '${T(l, "followed")}', st('${s}') + '<br>' + muted((f.power || 0) + ' ${T(l, "power_w")} · ' + (f.temperature || 0) + ' ${T(l, "temperature")} · ' + ((f.switch || 0) + (f.climate || 0)) + ' ${T(l, "switches")}'));
      const sub = at('${s}', 'subtracted_w') || 0; if (sub) out += line(BLUE, '${T(l, "subtracted")}', sub + ' W');
      const named = at('${s}', 'named_appliances') || []; if (named.length) out += line(GREEN, '${T(l, "named")}', escH(named.join(', ')));
      if (r) out += line(AMBER, '<b>${T(l, "history_running")}</b>', '${T(l, "day_of")}'.replace('{0}', r.days_done).replace('{1}', r.days) + '<br>' + muted(r.cycles_found + ' ${T(l, "cycles_so_far")}'));
      else if (h) out += line(GREY, '${T(l, "history_last")}', when(h.ran_at) + '<br>' + muted(h.cycles_found + ' ${T(l, "cycles")} · ' + h.unknown + ' ${T(l, "unknown_l")}'));
      return out;` }));
    right.push(heading(T(l, "metered"), "mdi:power-plug-outline"));
    right.push(luxPanel({ entity: s, update: [s], rgbJs: "BLUE", htmlJs: `
      const M = at('${s}', 'metered') || [];
      const all = M.filter((d) => !d.mirror && (d.subtracted || d.observations > 0));
      const used = [];
      for (const d of all) { const o = used.find((x) => x.name === d.name);
        if (!o) used.push({ ...d }); else { o.watts = Math.max(o.watts, d.watts); o.observations = Math.max(o.observations, d.observations);
          if (d.subtracted && !o.subtracted) { o.subtracted = true; o.shares = d.shares; } } }
      let out = '';
      for (const d of used) {
        const sh = d.shares ? muted(' · L1/L2/L3 ' + d.shares.join('/') + ' %') : '';
        out += line(d.subtracted ? GREEN : AMBER, escH(d.name) + '<br>' + (d.subtracted ? muted('${T(l, "subtracting")}') + sh : muted('${T(l, "learning_n")} ' + Math.min(d.observations, 6) + '/6')), d.watts + ' W');
      }
      if (!used.length) out += muted('${T(l, "no_metered")}');
      const rest = M.length - all.length;
      if (rest > 0) out += '<div style="padding-top:6px">' + muted('${T(l, "followed_more")}'.replace('{0}', rest)) + '</div>';
      return out;` }));
  }
  const sections = [{ type: "grid", cards: left }];
  if (right.length) sections.push({ type: "grid", cards: right });
  return { title: T(l, "tech"), path: "technology", type: "sections", max_columns: 2, sections };
}

function luxDiagnosticsView(m, e, l, fuse) {
  const comma = l === "en" ? "." : ",";
  const ids = (keys) => keys.map((k) => e[k]).filter(Boolean);
  const E = Object.fromEntries(Object.entries(e));
  const watch = ids(["conf_online", "pi_0", "data_source", "u_0", "u_1", "u_2", "max_i_0", "max_i_1", "max_i_2"]);
  const issues = `
    const E = ${JSON.stringify(E)}; const out = [];
    const ps = st(E.pi_0); if (!ps || ps === 'unavailable' || ps === 'unknown') out.push('${T(l, "meter_err")}');
    const cloud = st(E.conf_online); if (cloud && !['online', 'on', 'true', 'connected'].includes(String(cloud).toLowerCase())) out.push('${T(l, "cloud_offline")}');
    if (E.data_source && at(E.data_source, 'stream_status') === 'error') out.push('${T(l, "stream_err")}'.replace('{0}', escH(at(E.data_source, 'last_error') || '${T(l, "st_error")}')));
    ['u_0', 'u_1', 'u_2'].forEach((k, i) => { const v = num(st(E[k])); if (v !== null && (v < 207 || v > 253)) out.push('${T(l, "voltage_out")}'.replace('{0}', 'L' + (i + 1)).replace('{1}', v.toFixed(0))); });
    ['max_i_0', 'max_i_1', 'max_i_2'].forEach((k, i) => { const v = num(st(E[k])); if (v !== null && v >= ${fuse} * 0.9) out.push('${T(l, "near_fuse")}'.replace('{0}', 'L' + (i + 1)).replace('{1}', v.toFixed(1).replace('.', '${comma}')).replace('{2}', ${fuse})); });`;
  const left = [heading(T(l, "needs_attention"), "mdi:alert-circle-outline"),
    luxPanel({ entity: watch[0], update: watch, rgbJs: `(() => { ${issues} return out.length ? RED : ((at(E.nilm_status, 'unreliable') || []).length ? AMBER : GREEN); })()`, htmlJs: `${issues}
      const lost = (at(E.nilm_status, 'unreliable') || []).length;
      if (!out.length && !lost) return line(GREEN, '${T(l, "all_ok")}', '');
      return out.map((t) => line(RED, t, '')).join('') +
        (lost ? line(AMBER, '${T(l, "misplaced")}'.replace('{0}', lost), '') : '');` })];
  // Something wrong? One tap to the integration page, where Configure has "Report a problem".
  if (m.report) left.push(luxButton({ name: T(l, "report_btn"), icon: "mdi:email-alert-outline", rgb: "239,154,154",
    tap_action: { action: "navigate", navigation_path: `/config/integrations/integration/${DOMAIN}` } }));
  const conn = ["conf_online", "conf_v", "ip_address", "conf_wifi_ssid"].filter((k) => e[k]);
  if (conn.length) {
    left.push(heading(T(l, "connection"), "mdi:lan-connect"));
    left.push(luxPanel({ entity: e[conn[0]], update: ids(conn), rgbJs: "BLUE", htmlJs: `
      const C = ${JSON.stringify(conn.map((k) => [k, e[k], T(l, "n_" + k)]))};
      return C.map(([k, id, label]) => { const v = st(id); const ok = k !== 'conf_online' || ['online', 'on', 'true', 'connected'].includes(String(v).toLowerCase());
        return line(ok ? (k === 'conf_online' ? GREEN : GREY) : RED, label, escH(v ?? '–')); }).join('');` }));
  }
  if (e.conf_online) left.push(heading(T(l, "cloud_7d"), "mdi:cloud-check-outline"), { type: "history-graph", hours_to_show: 168,
    entities: [{ entity: e.conf_online, name: T(l, "n_conf_online") }] });
  const ph = ids(["u_0", "u_1", "u_2", "i_0", "i_1", "i_2", "max_i_0", "max_i_1", "max_i_2"]);
  const right = [heading(T(l, "phases_w"), "mdi:sine-wave"),
    luxPanel({ entity: ph[0], update: ph, rgbJs: "BLUE", htmlJs: `
      const E = ${JSON.stringify(E)};
      const f = (k, d) => { const v = num(st(E[k])); return v === null ? '–' : v.toFixed(d).replace('.', '${comma}'); };
      let out = '';
      for (const i of [0, 1, 2]) {
        const u = num(st(E['u_' + i])), mx = num(st(E['max_i_' + i]));
        const rgb = (u !== null && (u < 207 || u > 253)) || (mx !== null && mx >= ${fuse} * 0.9) ? RED : (mx !== null && mx >= ${fuse} * 0.64 ? AMBER : GREEN);
        out += line(rgb, '<b>L' + (i + 1) + '</b>', f('u_' + i, 1) + ' V · ' + f('i_' + i, 1) + ' A<br>' + muted('${T(l, "max")} ' + f('max_i_' + i, 1) + ' A'));
      }
      return out + '<div style="padding-top:6px">' + muted('${T(l, "fuse_w")} ${fuse} A') + '</div>';` })];
  const en = ["ic", "ec", "peak_pi"].filter((k) => e[k]);
  if (en.length) {
    right.push(heading(T(l, "energy"), "mdi:lightning-bolt"));
    right.push(luxPanel({ entity: e[en[0]], update: ids(en), rgbJs: "AMBER", htmlJs: `
      const N = ${JSON.stringify(en.map((k) => [e[k], T(l, { ic: "import_total", ec: "export_total", peak_pi: "peak_import" }[k])]))};
      const fmt = (s) => { if (!s) return '–'; const u = s.attributes.unit_of_measurement || ''; let v = parseFloat(s.state);
        if (Number.isNaN(v)) return s.state; let unit = u;
        if (u === 'W' && v >= 1000) { v = v / 1000; unit = 'kW'; }
        return v.toLocaleString('${l === "en" ? "en-GB" : l === "fi" ? "fi-FI" : "sv-SE"}', { maximumFractionDigits: unit === 'kWh' ? 0 : 2 }) + ' ' + unit; };
      return N.map(([id, label]) => line(GREY, label, fmt(states[id]))).join('');` }));
  }
  const devKeys = ["serial_number", "mac_address", "conf_fuse", "conf_channel", "conf_timezone", "ts"].filter((k) => e[k]);
  if (devKeys.length) {
    right.push(heading(T(l, "device_info"), "mdi:information-outline"));
    right.push(luxPanel({ entity: e[devKeys[0]], update: ids(devKeys), rgbJs: "GREY", htmlJs: `
      const D = ${JSON.stringify(devKeys.map((k) => [k, e[k], T(l, "n_" + k)]))};
      return D.map(([k, id, label]) => { const s = states[id]; let v = s ? s.state : '–';
        if (k === 'ts') v = when(v); else if (s && s.attributes.unit_of_measurement) v += ' ' + s.attributes.unit_of_measurement;
        return line(GREY, label, escH(v)); }).join('');` }));
  }
  // Last on the view, small: who stands behind the integration and what support to expect.
  right.push(full({ type: "markdown", text_only: true, content: `<font color="gray">${T(l, "disclaimer")}</font>` }));
  return { title: T(l, "diagnostics"), path: "diagnostics", type: "sections", max_columns: 2,
    sections: [{ type: "grid", cards: left }, { type: "grid", cards: right }] };
}

function settingsView(m, e, l, lux) {
  const open = (path) => ({ action: "navigate", navigation_path: path });
  const libJs = () => `const s = entity; if (s.state !== 'on') return ${JSON.stringify(T(l, "share_off"))};
       const n = s.attributes.entries || 0; const m = s.attributes.count || 0;
       const got = n ? n + ' ' + ${JSON.stringify(T(l, "lib_models"))} + (s.attributes.early ? ' (' + s.attributes.early + ' ' + ${JSON.stringify(T(l, "lib_early"))} + ')' : '') : ${JSON.stringify(T(l, "lib_none"))};
       const give = m + ' ' + ${JSON.stringify(T(l, "share_ready"))};
       return got + ' · ' + give;`;
  const switches = [["setting_share", "set_library", "mdi:book-open-variant", "255,171,64"],
    ["setting_appliance_learning", "set_learning", "mdi:brain", "186,104,200"],
    ["setting_dashboard_advanced", "set_advanced", "mdi:tune-variant", "100,181,246"],
    ["setting_prefer_sse", "set_sse", "mdi:broadcast", "77,208,225"]].filter(([k]) => e[k]).map(([k, label, icon, rgb]) => {
    const on = T(l, "set_on"), off = T(l, "set_off"), name = T(l, label), desc = T(l, label + "_d");
    const live = k === "setting_share";
    return lux ? luxButton({ entity: e[k], icon, rgb, desc: live ? `[[[ ${libJs()} ]]]` : desc, nameJs: `${JSON.stringify(name + ": ")} + (entity.state === 'on' ? '${on}' : '${off}')`, tap_action: { action: "toggle" } })
      : { type: "button", entity: e[k], name, icon, show_state: true, tap_action: { action: "toggle" } };
  });
  const link = (key, icon, rgb, path, descJs, update) => {
    if (!lux) return { type: "button", name: T(l, key), icon, tap_action: open(path) };
    const card = luxButton({ name: T(l, key), desc: descJs ? `[[[ ${descJs} ]]]` : T(l, key + "_d"), icon, rgb, tap_action: open(path) });
    return update && update.length ? { ...card, triggers_update: update } : card;
  };
  const integration = `/config/integrations/integration/${DOMAIN}`;
  // Price: one compact card with the current margin, tax and monthly fees; every price setting is
  // changed in Change settings, so the tab has no sliders. The number entities stay for automations.
  const price = ["setting_price_margin", "setting_electricity_tax", "setting_fee_energy_month", "setting_fee_transfer_month"].map((k) => e[k] || "");
  const cap = (t) => t.charAt(0).toUpperCase() + t.slice(1);
  const priceJs = `const P = ${JSON.stringify(price)};
      const f = (id) => { const s = id && states[id]; const v = s ? parseFloat(s.state) : NaN;
        return Number.isNaN(v) ? '–' : v.toLocaleString('${l === "en" ? "en-GB" : l === "fi" ? "fi-FI" : "sv-SE"}', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); };
      const u = (id, d) => (id && states[id] && states[id].attributes.unit_of_measurement) || d;
      return ${JSON.stringify(cap(T(l, "set_margin")) + " ")} + f(P[0]) + ' ' + u(P[0], 'c/kWh') + ' · ' + ${JSON.stringify(T(l, "set_tax") + " ")} + f(P[1]) + ' ' + u(P[1], 'c/kWh') +
        ' · ' + ${JSON.stringify(T(l, "set_fees") + " ")} + f(P[2]) + ' + ' + f(P[3]) + ' ' + u(P[2], 'EUR/month');`;
  const iv = e.setting_update_interval;
  const configureJs = iv ? `const s = states['${iv}']; const v = s ? parseFloat(s.state) : NaN;
      return ${JSON.stringify(T(l, "set_configure_d"))} + (Number.isNaN(v) ? '' : ' ' + Math.round(v) + ' s');` : null;
  const cards = [
    ...(switches.length ? [heading(T(l, "set_features"), "mdi:toggle-switch-outline"), ...switches] : []),
    ...(e.setting_alarm_warn_pct && e.setting_alarm_effect_limit_w && e.alarm_fuse && e.alarm_effect ? [heading(T(l, "set_alarms"), "mdi:bell-alert-outline"),
      luxButton({ entity: e.alarm_fuse, icon: "mdi:fuse-alert", rgb: "239,83,80", name: T(l, "al_fuse"),
        desc: `[[[ const w = states['${e.setting_alarm_warn_pct}']; const f = entity.attributes.fuse_a; return ${JSON.stringify(T(l, "al_warns") + " ")} + (w ? Math.round(w.state) : '–') + ' % ' + ${JSON.stringify(T(l, "al_fuse_d"))} + (f ? ' (' + f + ' A)' : ''); ]]]`,
        tap_action: { action: "more-info", entity: e.setting_alarm_warn_pct } }),
      luxButton({ entity: e.alarm_effect, icon: "mdi:chart-bell-curve-cumulative", rgb: "255,138,101", name: T(l, "al_effect"),
        desc: `[[[ const own = states['${e.setting_alarm_effect_limit_w}']; const a = entity.attributes; const v = own ? parseFloat(own.state) : 0;
          return ${JSON.stringify(T(l, "al_limit") + ": ")} + (v > 0 ? v.toFixed(1) + ' kW (' + ${JSON.stringify(T(l, "al_own"))} + ')' : (a.month_peak_w / 1000).toFixed(1) + ' kW (' + ${JSON.stringify(T(l, "al_month"))} + ')') + ' · ' + (a.periods || 4) + ' × 15 min'; ]]]`,
        tap_action: { action: "more-info", entity: e.setting_alarm_effect_limit_w } })] : []),
    heading(T(l, "set_more"), "mdi:cog-outline"),
    ...(price.some(Boolean) ? [link("set_price", "mdi:cash-multiple", "102,187,106", integration, priceJs, price.filter(Boolean))] : []),
    link("set_configure", "mdi:cog", "255,202,40", integration, configureJs, iv ? [iv] : null),
    link("set_report", "mdi:email-fast-outline", "129,199,132", integration),
    link("set_repairs", "mdi:wrench-outline", "239,154,154", "/config/repairs"),
    full({ type: "markdown", text_only: true, content: `<font color="gray">${T(l, "set_note")}</font>` })];
  return { title: T(l, "settings"), path: "settings", type: "sections", max_columns: 2,
    sections: [{ type: "grid", cards }] };
}

function techView(m, e, l, lux) {
  if (lux) return luxTechView(m, e, l);
  const left = [heading(T(l, "integration"), "mdi:puzzle")];
  const s = e.nilm_status;
  const buttons = [];
  if (m.host) {
    const url = { action: "url", url_path: `http://${m.host}/ui` };
    buttons.push(lux ? luxButton({ name: T(l, "webui"), icon: "mdi:open-in-new", rgb: "100,181,246", tap_action: url })
      : { type: "button", name: T(l, "webui"), icon: "mdi:open-in-new", tap_action: url, show_state: false });
  }
  if (m.learning) {
    const learn = { action: "perform-action", perform_action: `${DOMAIN}.learn_from_history`, data: { days: 7, entry_id: m.entry_id },
      confirmation: { text: T(l, "learn_confirm") } };
    buttons.push(lux ? luxButton({
      name: T(l, "learn_history"), icon: "mdi:history", rgb: "255,179,0", tap_action: learn, entity: s,
      nameJs: s ? `(entity && entity.attributes.history_running) ? '${T(l, "learning_running")} ' + entity.attributes.history_running.days_done + '/' + entity.attributes.history_running.days + ' ${T(l, "days")}' : '${T(l, "learn_history")}'` : null,
      busyJs: s ? "entity && entity.attributes.history_running" : null })
      : { type: "button", name: T(l, "learn_history"), icon: "mdi:history", tap_action: learn, show_state: false });
  }
  if (buttons.length) left.push(grid2(buttons));

  if (m.sse) {
    const d = e.data_source;
    const st = ["connected", "unsupported", "error", "starting", "stopped"]
      .map((k) => `'${k}': '${T(l, "st_" + k)}'`).join(", ");
    left.push(heading(T(l, "live"), "mdi:access-point-network"));
    left.push({ type: "markdown", content: !d ? T(l, "sse_off") :
      `{% set s = '${d}' %}{% set last = state_attr(s, 'last_stream_message') %}| | |\n|---|---|\n` +
      `| ${T(l, "source")} | **{{ '${T(l, "sse")}' if is_state(s, 'sse') else '${T(l, "polling")}' }}** |\n` +
      `| ${T(l, "stream_status")} | {{ {${st}}.get(state_attr(s, 'stream_status'), state_attr(s, 'stream_status')) }} |\n` +
      `| ${T(l, "messages")} | {{ state_attr(s, 'stream_messages') }} |\n` +
      `| ${T(l, "reconnects")} | {{ state_attr(s, 'reconnects') if state_attr(s, 'reconnects') is not none else '–' }} |\n` +
      `| ${T(l, "last_message")} | {{ (last | as_datetime | as_local).strftime('%H:%M:%S') if last else '–' }} |\n` +
      `| ${T(l, "last_error")} | {{ state_attr(s, 'last_error') or '–' }} |` });
    if (d) left.push(heading(T(l, "sse_or_polling"), "mdi:swap-horizontal"), { type: "history-graph", hours_to_show: 24, entities: [{ entity: d, name: T(l, "source") }] });
  }

  const right = [];
  if (m.learning && s) {
    const dc = l === "en" ? "." : ",";
    right.push(heading(T(l, "learning"), "mdi:brain"));
    right.push({ type: "markdown", content:
      `{% set s = '${s}' %}{% set c = state_attr(s, 'cycles') or {} %}{% set f = state_attr(s, 'followed') or {} %}` +
      `{% set h = state_attr(s, 'last_history') %}{% set r = state_attr(s, 'history_running') %}| | |\n|---|---|\n` +
      `| ${T(l, "unknown_cycles")} | {{ c.get('new', 0) }} |\n| ${T(l, "auto")} | {{ c.get('auto', 0) }} |\n` +
      `| ${T(l, "labelled")} | {{ c.get('labelled', 0) }} |\n| ${T(l, "masked")} | {{ c.get('masked', 0) }} |\n` +
      `| ${T(l, "ignored")} | {{ c.get('ignored', 0) }} |\n` +
      `| ${T(l, "followed")} | {{ states(s) }}: {{ f.get('power', 0) }} ${T(l, "power_w")}, {{ f.get('temperature', 0) }} ${T(l, "temperature")}, {{ f.get('switch', 0) + f.get('climate', 0) }} ${T(l, "switches")} |\n` +
      `| ${T(l, "subtracted")} | {{ state_attr(s, 'subtracted_w') }} W |\n` +
      `| ${T(l, "named")} | {{ (state_attr(s, 'named_appliances') or []) | join(', ') or '–' }} |\n` +
      `| ${T(l, "model")} | {{ '${T(l, "loaded")}' if state_attr(s, 'model_loaded') else '${T(l, "none")}' }} |\n` +
      `{% if r %}| **${T(l, "history_running")}** | **${T(l, "day_of", "{{ r.days_done }}", "{{ r.days }}")}** · {{ r.cycles_found }} ${T(l, "cycles_so_far")} · ${T(l, "started")} {{ (r.started | as_datetime | as_local).strftime('%H:%M') }} |` +
      `{% else %}| ${T(l, "history_last")} | {% if h %}{{ (h.ran_at | as_datetime | as_local).strftime('%-d.%-m %H:%M') }}: {{ h.cycles_found }} ${T(l, "cycles")}, {{ h.unknown }} ${T(l, "unknown_l")}, {{ h.already_known }} ${T(l, "known_l")}{% else %}–{% endif %} |{% endif %}` });
    right.push(heading(T(l, "metered"), "mdi:power-plug-outline"));
    right.push({ type: "markdown", content:
      `{% set m = state_attr('${s}', 'metered') or [] %}{% if not m %}${T(l, "no_metered")}{% else %}` +
      `| ${T(l, "device")} | ${T(l, "now")} | L1 / L2 / L3 | ${T(l, "status")} |\n|---|---:|:---:|---|\n` +
      `{% for d in m[:15] %}| {{ d.name }} | {{ d.watts }} W | {{ (d.shares | join(' / ')) ~ ' %' if d.shares else '–' }} | ` +
      `{{ '${T(l, "mirror")}' if d.mirror else ('${T(l, "subtracting")}' if d.subtracted else '${T(l, "learning_n")} ' ~ ([d.observations, 6] | min) ~ '/6') }} |\n{% endfor %}` +
      `{% if m | length > 15 %}\n… +{{ m | length - 15 }}{% endif %}{% endif %}` });
  }
  const sections = [{ type: "grid", cards: left }];
  if (right.length) sections.push({ type: "grid", cards: right });
  return { title: T(l, "tech"), path: "technology", type: "sections", max_columns: 2, sections };
}

function diagnosticsView(m, e, l, hass, lux, fuse) {
  if (lux) return luxDiagnosticsView(m, e, l, fuse);
  const rows = (keys) => keys.filter((k) => e[k]).map((k) => ({ entity: e[k], name: T(l, `n_${k}`) }));
  const list = (keys) => ({ type: "entities", show_header_toggle: false, state_color: true, entities: rows(keys) });
  const left = [heading(T(l, "connection"), "mdi:lan-connect"),
    list(["conf_online", "conf_v", "ip_address", "conf_wifi_ssid"])];
  if (e.conf_online) left.push(heading(T(l, "cloud_7d"), "mdi:cloud-check-outline"), { type: "history-graph", hours_to_show: 168,
    entities: [{ entity: e.conf_online, name: T(l, "n_conf_online") }] });
  const dc = l === "en" ? "." : ",";
  const v = (k) => e[k] ? `{{ (states('${e[k]}') | float(0) | round(1) | string) | replace('.', '${dc}') }}` : "–";
  const right = [heading(T(l, "phases_tbl"), "mdi:sine-wave"), { type: "markdown", content:
    `| | V | A | ${T(l, "max")} A |\n|---|---:|---:|---:|\n` +
    [0, 1, 2].map((i) => `| **L${i + 1}** | ${v(`u_${i}`)} | ${v(`i_${i}`)} | ${v(`max_i_${i}`)} |`).join("\n") },
  heading(T(l, "energy"), "mdi:lightning-bolt"),
  { type: "entities", show_header_toggle: false, entities: [
    e.ic && { entity: e.ic, name: T(l, "import_total") }, e.ec && { entity: e.ec, name: T(l, "export_total") },
    e.peak_pi && { entity: e.peak_pi, name: T(l, "peak_import") }].filter(Boolean) }];
  const sections = [{ type: "grid", cards: left }, { type: "grid", cards: right },
    { type: "grid", cards: [heading(T(l, "device_info"), "mdi:information-outline"),
      list(["serial_number", "mac_address", "conf_fuse", "conf_channel", "conf_timezone", "ts"])] }];
  return { title: T(l, "diagnostics"), path: "diagnostics", type: "sections", max_columns: 3, sections };
}

async function defined(tag, ms) {
  if (customElements.get(tag)) return true;
  return Promise.race([customElements.whenDefined(tag).then(() => true),
    new Promise((res) => setTimeout(() => res(false), ms))]);
}

// Tab labels: text. With 6 or more tabs every tab of the dashboard gets an icon instead (the name stays
// as its label), so that the tabs of one dashboard look alike. Same rule as the Cozify Hub dashboard.
const TAB_ICONS = { overview: "mdi:home", cost: "mdi:cash-multiple", appliances: "mdi:home-lightning-bolt",
  technology: "mdi:router-wireless", diagnostics: "mdi:stethoscope", settings: "mdi:tune-variant" };
function tabIcons(views) {
  if (views.length >= 6) views.forEach((v) => { v.icon = TAB_ICONS[v.path] || "mdi:view-dashboard"; });
}

class CozifyHanDashboardStrategy extends HTMLElement {
  static async generate(config, hass) {
    const l = lang(hass);
    let meters = [];
    try {
      meters = (await hass.callWS({ type: `${DOMAIN}/dashboard` })).meters || [];
    } catch (err) {
      meters = [];
    }
    if (!meters.length) {
      return { title: "Cozify HAN", views: [{ title: T(l, "overview"), cards: [{ type: "markdown", content: T(l, "no_meter") }] }] };
    }
    // wait for the custom cards at once (they load in parallel), at most 1.5 s
    const [hasButton, hasApex, hasSankey] = config.luxury === false ? [false, false, false]
      : await Promise.all([defined("button-card", 1500), defined("apexcharts-card", 1500), defined("sankey-chart", 1500)]);
    const lux = hasButton;
    const apex = lux && hasApex;
    const build = (m, diag = "diagnostics") => {  // diag: the diagnostics view's path
      const e = m.entities || {};
      const fuse = parseFloat((hass.states[e.conf_fuse] || {}).state) || 25;
      const cost = costTab(m, e, l, lux, apex, hass);
      const advanced = !!config.advanced || !!m.advanced;     // the dashboard setting or the switch on the Settings tab
      const views = [overview(m, e, l, lux, apex, fuse, hass, advanced ? diag : false), ...(cost ? [cost] : []),
        ...(m.learning || m.learning_elsewhere ? [appliancesView(m, e, l, lux, hass, lux && hasSankey)] : []),    // the switch is on the Settings tab
        settingsView(m, e, l, lux)];
      if (advanced) views.push(techView(m, e, l, lux), diagnosticsView(m, e, l, hass, lux, fuse));
      tabIcons(views);
      if (!m.setup && views[0].sections) {
        // The setup guide has not been run: one button at the very top, gone once it has.
        const open = { action: "navigate", navigation_path: `/config/integrations/integration/${DOMAIN}` };
        views[0].sections.unshift({ type: "grid", column_span: 2, cards: [Object.assign(
          lux ? luxButton({ name: T(l, "setup_hint"), icon: "mdi:rocket-launch-outline", rgb: "255,202,40", tap_action: open })
            : { type: "button", name: T(l, "setup_hint"), icon: "mdi:rocket-launch-outline", tap_action: open },
          { grid_options: { columns: "full", rows: "auto" } })] });
      }
      return views;
    };
    setLocNames(meters, l);
    const picked = meters.find((x) => x.entry_id === config.entry_id);
    // A device marked as a test device is not one of the houses (it can still be picked by its entry).
    if (meters.some((x) => !x.test)) meters = meters.filter((x) => !x.test);
    if (picked || meters.length === 1) {
      const m = picked || meters[0];
      return { title: meters.length > 1 ? m.title : "Cozify HAN", views: build(m) };
    }
    // Several houses: one tab per house (its overview); the house's other views open from buttons on it.
    const slug = (t, i) => (String(t).toLowerCase().normalize("NFD").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "han") + "-" + (i + 1);
    const go = (path) => ({ action: "navigate", navigation_path: `/${window.location.pathname.split("/")[1]}/${path}` });
    const views = [];
    meters.forEach((m, i) => {
      const prefix = slug(m.title, i), own = build(m, `${prefix}-diagnostics`);
      const links = own.slice(1).map((v) => ({ title: v.title, path: `${prefix}-${v.path}`, icon: v.path === "appliances" ? "mdi:home-lightning-bolt" : v.path === "settings" ? "mdi:cog-outline" : v.path === "technology" ? "mdi:chip" : "mdi:stethoscope" }));
      own.forEach((v, k) => {
        v.path = k === 0 ? prefix : `${prefix}-${v.path}`;
        if (k === 0) { v.title = m.title; v.icon = undefined; } else { v.subview = true; v.title = `${m.title}: ${v.title}`; v.back_path = `/${window.location.pathname.split("/")[1]}/${prefix}`; }
      });
      const nav = { type: "grid", column_span: 2, cards: [{ type: "grid", columns: links.length, square: false,
        grid_options: { columns: "full", rows: "auto" },
        cards: links.map((x) => (lux ? luxButton({ name: x.title, icon: x.icon, rgb: "100,181,246", tap_action: go(x.path) })
          : { type: "button", name: x.title, icon: x.icon, tap_action: go(x.path) })) }] };
      own[0].sections = [nav, ...(own[0].sections || [])];
      views.push(...own);
    });
    return { title: "Cozify HAN", views };
  }

  static async getConfigElement() {
    return document.createElement(`${TYPE}-strategy-editor`);
  }
}

class CozifyHanStrategyEditor extends HTMLElement {
  set hass(hass) { this._hass = hass; this._render(); }

  setConfig(config) { this._config = config; this._render(); }

  _render() {
    if (!this._hass || !this._config) return;
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.addEventListener("value-changed", (ev) => {
        this._config = { ...this._config, ...ev.detail.value };
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: this._config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    const l = lang(this._hass);
    this._form.hass = this._hass;
    this._form.data = { advanced: false, luxury: true, ...this._config };
    this._form.schema = [
      { name: "advanced", selector: { boolean: {} } },
      { name: "luxury", selector: { boolean: {} } },
      { name: "entry_id", selector: { config_entry: { integration: DOMAIN } } },
    ];
    this._form.computeLabel = (s) => T(l, `opt_${s.name}`);
  }
}

if (!customElements.get(`ll-strategy-dashboard-${TYPE}`)) {
  customElements.define(`ll-strategy-dashboard-${TYPE}`, CozifyHanDashboardStrategy);
  customElements.define(`${TYPE}-strategy-editor`, CozifyHanStrategyEditor);
  window.customStrategies = window.customStrategies || [];
  window.customStrategies.push({
    type: TYPE,
    strategyType: "dashboard",
    name: "Cozify HAN",
    description: T(lang(document.querySelector("home-assistant")?.hass), "strategy_desc"),
    documentationURL: "https://github.com/cozify/han-home-assistant",
  });
}
