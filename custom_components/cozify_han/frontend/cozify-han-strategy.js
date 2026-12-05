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
 *   luxury:   true    glowing cards when button-card is installed (HACS);
 *                     built-in cards otherwise
 *   entry_id:         which meter, when there are several
 *
 * The entities are looked up with the websocket command cozify_han/dashboard,
 * so renaming them does not break the dashboard.
 */
const TYPE = "cozify-han";
const DOMAIN = "cozify_han";

const STR = {
  en: {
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
    hints: "Hints", cycle_type: "Cycle type", hits: "Hits", phase_short: "phase",
    no_hints: "No hints yet. They appear when a device changes as a cycle starts.",
    hint_rule: "Five hits and at least 80 % of cases: the cycle is named automatically.",
    from_170: "Shown from version 1.7.0.",
    connection: "Connection", voltage: "Voltage", current: "Current", energy: "Energy",
    import_total: "Imported", export_total: "Exported", peak_import: "Peak import", device_info: "Device",
    cloud_7d: "Cloud connection, 7 days", max: "Max",
    no_meter: "No Cozify HAN found. Add the integration first.",
    opt_advanced: "Advanced: Technology and Diagnostics tabs", opt_luxury: "Luxury cards (needs button-card from HACS)",
    opt_entry_id: "Meter", opt_language: "Language (empty: same as Home Assistant)",
    when: "When", suggestion: "Suggestion", phases_tbl: "Phases",
    n_conf_online: "Cloud", n_conf_v: "Firmware", n_ip_address: "IP address", n_conf_wifi_ssid: "Wi-Fi",
    n_serial_number: "Serial number", n_mac_address: "MAC", n_conf_fuse: "Main fuse", n_conf_channel: "Update channel",
    n_conf_timezone: "Time zone", n_ts: "Last reading",
    strategy_desc: "Power, price, phases and the appliances it recognises. Switch on Advanced for technology and diagnostics.",
  },
  sv: {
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
    hints: "Ledtrådar", cycle_type: "Cykeltyp", hits: "Träffar", phase_short: "fas",
    no_hints: "Inga ledtrådar ännu. De dyker upp när en enhet ändras samtidigt som en cykel startar.",
    hint_rule: "Fem träffar och minst 80 % av fallen: cykeln döps automatiskt.",
    from_170: "Visas från version 1.7.0.",
    connection: "Anslutning", voltage: "Spänning", current: "Ström", energy: "Energi",
    import_total: "Import totalt", export_total: "Export totalt", peak_import: "Maxeffekt import", device_info: "Enhet",
    cloud_7d: "Molnanslutning, 7 dygn", max: "Max",
    no_meter: "Ingen Cozify HAN hittades. Lägg till integrationen först.",
    opt_advanced: "Avancerat: flikarna Teknik och Diagnostik", opt_luxury: "Lyxkort (kräver button-card från HACS)",
    opt_entry_id: "Mätare", opt_language: "Språk (tomt: samma som Home Assistant)",
    when: "När", suggestion: "Förslag", phases_tbl: "Faser",
    n_conf_online: "Moln", n_conf_v: "Programversion", n_ip_address: "IP-adress", n_conf_wifi_ssid: "Wi-Fi",
    n_serial_number: "Serienummer", n_mac_address: "MAC", n_conf_fuse: "Huvudsäkring", n_conf_channel: "Uppdateringskanal",
    n_conf_timezone: "Tidszon", n_ts: "Senaste mätning",
    strategy_desc: "Effekt, pris, faser och apparaterna den känner igen. Slå på Avancerat för teknik och diagnostik.",
  },
  fi: {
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
    hints: "Vihjeet", cycle_type: "Jakson tyyppi", hits: "Osumat", phase_short: "vaihe",
    no_hints: "Ei vielä vihjeitä. Ne syntyvät, kun laite muuttuu samaan aikaan kun jakso alkaa.",
    hint_rule: "Viisi osumaa ja vähintään 80 % tapauksista: jakso nimetään automaattisesti.",
    from_170: "Näkyy versiosta 1.7.0 alkaen.",
    connection: "Yhteys", voltage: "Jännite", current: "Virta", energy: "Energia",
    import_total: "Ostettu yhteensä", export_total: "Myyty yhteensä", peak_import: "Huipputeho", device_info: "Laite",
    cloud_7d: "Pilviyhteys, 7 vrk", max: "Maks.",
    no_meter: "Cozify HAN -integraatiota ei löytynyt. Lisää integraatio ensin.",
    opt_advanced: "Edistynyt: Tekniikka- ja Diagnostiikka-välilehdet", opt_luxury: "Ylelliset kortit (vaatii button-cardin HACSista)",
    opt_entry_id: "Mittari", opt_language: "Kieli (tyhjä: sama kuin Home Assistantissa)",
    when: "Milloin", suggestion: "Ehdotus", phases_tbl: "Vaiheet",
    n_conf_online: "Pilvi", n_conf_v: "Laiteohjelmisto", n_ip_address: "IP-osoite", n_conf_wifi_ssid: "Wi-Fi",
    n_serial_number: "Sarjanumero", n_mac_address: "MAC", n_conf_fuse: "Pääsulake", n_conf_channel: "Päivityskanava",
    n_conf_timezone: "Aikavyöhyke", n_ts: "Viimeisin lukema",
    strategy_desc: "Teho, hinta, vaiheet ja tunnistetut laitteet. Valitse Edistynyt nähdäksesi tekniikan ja diagnostiikan.",
  },
};

const lang = (hass, forced) => {
  if (forced && STR[forced]) return forced;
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
const GLASS = (rgb, on = true) => [
  { padding: "12px 14px" }, { "border-radius": "20px" }, { height: "100%" },
  { transition: "all 0.4s ease" },
  { background: on ? `linear-gradient(135deg, rgba(${rgb},0.30) 0%, rgba(${rgb},0.06) 100%)` : "var(--ha-card-background, var(--card-background-color))" },
  { border: on ? `1px solid rgba(${rgb},0.65)` : "1px solid rgba(255,255,255,0.06)" },
  { "box-shadow": on ? `0 0 16px rgba(${rgb},0.35)` : "none" },
];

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

function luxButton({ name, icon, rgb, tap_action, entity, nameJs, busyJs }) {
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
      grid: [{ "grid-template-areas": "\"i n\"" }, { "grid-template-columns": "28px 1fr" }, { "column-gap": "8px" }],
      icon: [{ width: "22px" }, { color: `rgb(${rgb})` }, { filter: `drop-shadow(0 0 5px rgba(${rgb},0.9))` },
        { animation: busyJs ? `[[[ return ${busy} ? 'rotating 1.2s linear infinite' : 'none'; ]]]` : "none" }],
      name: [{ "justify-self": "start" }, { "font-size": "14px" }, { "font-weight": "600" }],
    },
    extra_styles: `@keyframes chpuls { 0%,100% { box-shadow: 0 0 10px rgba(${rgb},0.35); } 50% { box-shadow: 0 0 26px rgba(${rgb},0.95); } }`,
  };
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

// --- views -------------------------------------------------------------------
const heading = (text, icon) => ({ type: "heading", heading: text, icon });
const grid2 = (cards) => ({ type: "grid", columns: 2, square: false, cards });
const grid3 = (cards) => ({ type: "grid", columns: 3, square: false, cards });
const full = (card) => ({ ...card, grid_options: { columns: "full", rows: "auto" } });

function overview(m, e, l, lux, apex, fuse, hass) {
  const pr = e.price_current;
  const phases = [e.i_0, e.i_1, e.i_2].filter(Boolean);
  const comma = l === "en" ? "." : ",";
  const top = [];     // the key figures, across the whole width
  const cards = [];
  if (lux) {
    const hero = [];
    if (e.pi_0) hero.push(luxStat({
      entity: e.pi_0, name: T(l, "power_now"), icon: "mdi:flash",
      valueJs: "parseFloat(entity.state) || 0",
      textJs: `((parseFloat(entity.state) || 0) / 1000).toFixed(2).replace('.', '${comma}') + ' kW'`,
      zones: [[1500, "102,187,106"], [5000, "255,179,0"], [1e12, "239,83,80"]] }));
    if (pr) hero.push(luxStat({
      entity: pr, name: T(l, "price_now"), icon: "mdi:cash",
      valueJs: "parseFloat(entity.state) || 0",
      textJs: `(parseFloat(entity.state) || 0).toFixed(1).replace('.', '${comma}') + ' c'`,
      subJs: "entity.attributes.unit_of_measurement || ''",
      zones: [[10, "102,187,106"], [20, "255,179,0"], [1e12, "239,83,80"]] }));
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
    if (pr) hero.push({ type: "gauge", entity: pr, name: T(l, "price_now"), min: 0, max: 40, needle: true,
      segments: [{ from: 0, color: "#66bb6a" }, { from: 10, color: "#ffa726" }, { from: 20, color: "#ef5350" }] });
    if (hero.length) top.push(full(grid2(hero)));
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
    charts.push(full({
      type: "custom:apexcharts-card", graph_span: "24h", span: { start: "day" },
      experimental: { color_threshold: true },
      header: { show: true, title: T(l, "price_power"), show_states: false },
      now: { show: true, color: "#ffd54f", label: "" },
      apex_config: { legend: { show: true }, chart: { height: 230 } },
      yaxis: [{ id: "p", min: 0, decimals: 1, apex_config: { tickAmount: 4 } },
        { id: "c", min: 0, opposite: true, decimals: 0, apex_config: { tickAmount: 4 } }],
      series: [
        { entity: pr, name: T(l, "price_now"), unit: "c/kWh", yaxis_id: "c", show: { legend_value: false }, type: "line", curve: "stepline", color: "#4fc3f7",
          stroke_width: 2, extend_to: false,
          data_generator: "return (entity.attributes.prices || []).map(p => [p[0], Number(p[1])]);",
          color_threshold: [{ value: 0, color: "#66bb6a" }, { value: 10, color: "#ffa726" }, { value: 20, color: "#ef5350" }] },
        { entity: e.pi_0, name: T(l, "power_now"), unit: "kW", yaxis_id: "p", show: { legend_value: false }, type: "area", curve: "smooth", color: "#ffb300",
          opacity: 0.25, stroke_width: 1.8, transform: "return x / 1000;", group_by: { func: "avg", duration: "5min" } },
      ] }));
  } else if (e.pi_0) {
    charts.push(full({ type: "history-graph", title: T(l, "power_24h"), hours_to_show: 24,
      entities: [{ entity: e.pi_0, name: T(l, "power_now") }, ...(pr ? [{ entity: pr, name: T(l, "price_now") }] : [])] }));
  }
  if (e.ic) charts.push(full({ type: "statistics-graph", title: T(l, "per_day"), hide_legend: true,
    entities: [{ entity: e.ic, name: T(l, "per_day") }],
    stat_types: ["change"], period: "day", days_to_show: 7, chart_type: "bar" }));
  return { title: T(l, "overview"), path: "oversikt", type: "sections", max_columns: 2,
    sections: [
      ...(top.length ? [{ type: "grid", column_span: 2, cards: top }] : []),
      ...(cards.length ? [{ type: "grid", cards }] : []),
      ...(charts.length ? [{ type: "grid", cards: charts }] : [])] };
}

function shortName(hass, id) {
  const st = hass.states[id];
  const n = String((st && st.attributes.friendly_name) || id);
  const ent = (hass.entities || {})[id];
  const dev = ent && (hass.devices || {})[ent.device_id];
  const dn = dev ? (dev.name_by_user || dev.name || "") : "";
  return dn && n.startsWith(dn) ? n.slice(dn.length).trim() || n : n;
}

function appliancesView(m, e, l, lux, hass) {
  const sections = [];
  if (!m.learning) {
    sections.push({ type: "grid", cards: [heading(T(l, "learning_off"), "mdi:brain"),
      { type: "markdown", content: T(l, "learning_off_text") }] });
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
        { entity: e.nilm_category, name: T(l, "category") }] });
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
  return { title: T(l, "appliances"), path: "apparater", type: "sections", max_columns: 2, sections };
}

function techView(m, e, l, lux) {
  const left = [heading(T(l, "integration"), "mdi:puzzle")];
  const s = e.nilm_status;
  const buttons = [];
  if (m.host) {
    const url = { action: "url", url_path: `http://${m.host}/ui` };
    buttons.push(lux ? luxButton({ name: T(l, "webui"), icon: "mdi:open-in-new", rgb: "100,181,246", tap_action: url })
      : { type: "button", name: T(l, "webui"), icon: "mdi:open-in-new", tap_action: url, show_state: false });
  }
  if (m.learning) {
    const learn = { action: "perform-action", perform_action: `${DOMAIN}.learn_from_history`, data: { days: 7 },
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
    if (d) left.push({ type: "history-graph", title: T(l, "sse_or_polling"), hours_to_show: 24, entities: [{ entity: d, name: T(l, "source") }] });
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
    right.push(heading(T(l, "hints"), "mdi:lightbulb-on-outline"));
    right.push({ type: "markdown", content:
      `{% set hs = state_attr('${s}', 'hints') or [] %}{% if not hs %}${T(l, "no_hints")}{% else %}` +
      `| ${T(l, "device")} | ${T(l, "cycle_type")} | ${T(l, "hits")} |\n|---|---|---:|\n` +
      `{% for x in hs %}| {{ x.name }} | {{ x.phases }}-${T(l, "phase_short")} ≈{{ ('%.1f' | format((x.power_w or 0) / 1000)) | replace('.', '${dc}') }} kW | {{ x.count }} |\n{% endfor %}` +
      `\n${T(l, "hint_rule")}{% endif %}` });
  }
  const sections = [{ type: "grid", cards: left }];
  if (right.length) sections.push({ type: "grid", cards: right });
  return { title: T(l, "tech"), path: "teknik", type: "sections", max_columns: 2, sections };
}

function diagnosticsView(m, e, l, hass) {
  const rows = (keys) => keys.filter((k) => e[k]).map((k) => ({ entity: e[k], name: T(l, `n_${k}`) }));
  const list = (keys) => ({ type: "entities", show_header_toggle: false, state_color: true, entities: rows(keys) });
  const left = [heading(T(l, "connection"), "mdi:lan-connect"),
    list(["conf_online", "conf_v", "ip_address", "conf_wifi_ssid"])];
  if (e.conf_online) left.push({ type: "history-graph", title: T(l, "cloud_7d"), hours_to_show: 168,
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
  return { title: T(l, "diagnostics"), path: "diagnostik", type: "sections", max_columns: 3, sections };
}

async function defined(tag, ms) {
  if (customElements.get(tag)) return true;
  return Promise.race([customElements.whenDefined(tag).then(() => true),
    new Promise((res) => setTimeout(() => res(false), ms))]);
}

class CozifyHanDashboardStrategy extends HTMLElement {
  static async generate(config, hass) {
    const l = lang(hass, config.language);
    let meters = [];
    try {
      meters = (await hass.callWS({ type: `${DOMAIN}/dashboard` })).meters || [];
    } catch (err) {
      meters = [];
    }
    if (!meters.length) {
      return { title: "Cozify HAN", views: [{ title: T(l, "overview"), cards: [{ type: "markdown", content: T(l, "no_meter") }] }] };
    }
    const m = meters.find((x) => x.entry_id === config.entry_id) || meters[0];
    const e = m.entities || {};
    const lux = config.luxury !== false && await defined("button-card", 1500);
    const apex = lux && await defined("apexcharts-card", 500);
    const fuse = parseFloat((hass.states[e.conf_fuse] || {}).state) || 25;
    const views = [overview(m, e, l, lux, apex, fuse, hass), appliancesView(m, e, l, lux, hass)];
    if (config.advanced) views.push(techView(m, e, l, lux), diagnosticsView(m, e, l, hass));
    return { title: meters.length > 1 ? m.title : "Cozify HAN", views };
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
    const l = lang(this._hass, this._config.language);
    this._form.hass = this._hass;
    this._form.data = { advanced: false, luxury: true, ...this._config };
    this._form.schema = [
      { name: "advanced", selector: { boolean: {} } },
      { name: "luxury", selector: { boolean: {} } },
      { name: "language", selector: { select: { mode: "dropdown", options: [
        { value: "sv", label: "Svenska" }, { value: "fi", label: "Suomi" }, { value: "en", label: "English" }] } } },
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
