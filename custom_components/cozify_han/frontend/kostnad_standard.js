// Kostnad-standard: gemensamma byggstenar för kostnads- och besparingsflikar.
// Används av dashboardstrategierna i Cozify HAN och Cozify Hub.
// Samma utseende som kostnadsflikarna på Laxvägen, Grönbo och Billaddning.
//
// Ordning på fliken (alltid samma):
//   1. rubrik  2. periodväljare  3. totalbricka  4. nuläge (mätare/brickor)
//   5. grafer som följer väljaren  6. historiktabeller sist
//
// Texter: allt som visas är svenska som standard. Med `texts` (valfritt, till costView eller
// till varje funktion) byts de visade texterna, så att samma flik fungerar för alla användare:
//   { options: {"Idag": "Today", ...},      knapparnas text (alternativens VÄRDEN ändras aldrig)
//     titles:  {"Idag": "TODAY", ...},      totalbrickans rubrik per period
//     suffix:  {"Idag": "today", ...},      grafrubrikernas slut per period
//     collecting: "collecting history",     underraden när värdet saknas
//     history: "History",                   rubriken över historiken
//     comma: "." }                          decimaltecken
//
// Kräver: custom:button-card och custom:apexcharts-card.
// Om korten saknas ska strategin falla tillbaka på inbyggda kort
// (tile + statistics-graph) i samma ordning.

export const PERIODS = ["Idag", "24 h", "7 d", "Månad", "År"];

const PERIOD_TITLES = {
  "Idag": "IDAG",
  "24 h": "SENASTE 24 H",
  "7 d": "SENASTE 7 DYGN",
  "Månad": "DENNA MÅNAD",
  "År": "DETTA ÅR",
};

const TITLE_SUFFIX = {
  "Idag": "idag", "24 h": "24 h", "7 d": "7 d", "Månad": "månad", "År": "år",
};

// Tidsinställningar för apexcharts per period.
//   live  = effekt, pris och annat med tät upplösning
//   daily = en stapel per dygn (Idag/24 h/7 d visar alla 7 dygn)
//   event = en stapel per händelse (t.ex. laddning)
export const SPANS = {
  live: {
    "Idag":  { graph_span: "24h", span: { start: "day" }, group: { duration: "5min", func: "avg" } },
    "24 h":  { graph_span: "24h", group: { duration: "5min", func: "avg" } },
    "7 d":   { graph_span: "7d", group: { duration: "1h", func: "avg" } },
    "Månad": { graph_span: "31d", span: { start: "month" }, statistics: { type: "mean", period: "hour", align: "middle" } },
    "År":    { graph_span: "60d", span: { end: "day", offset: "+1d" }, statistics: { type: "mean", period: "day", align: "middle" } },
  },
  daily: {
    "Idag":  { graph_span: "7d", span: { end: "day", offset: "+1d" }, suffix: "7 d" },
    "24 h":  { graph_span: "7d", span: { end: "day", offset: "+1d" }, suffix: "7 d" },
    "7 d":   { graph_span: "7d", span: { end: "day", offset: "+1d" } },
    "Månad": { graph_span: "31d", span: { start: "month" } },
    "År":    { graph_span: "366d", span: { start: "year" } },
  },
  event: {
    "Idag":  { graph_span: "24h", span: { start: "day" } },
    "24 h":  { graph_span: "24h" },
    "7 d":   { graph_span: "7d", span: { end: "day", offset: "+1d" } },
    "Månad": { graph_span: "31d", span: { start: "month" } },
    "År":    { graph_span: "366d", span: { start: "year" } },
  },
};

// 1. Periodväljaren: fem glödande knappar på en rad.
// periodEntity är en select eller input_select med alternativen i PERIODS.
export function periodSelector(periodEntity, texts = {}) {
  const domain = periodEntity.split(".")[0]; // "select" eller "input_select"
  return {
    type: "grid",
    columns: 5,
    square: false,
    cards: PERIODS.map((option) => ({
      type: "custom:button-card",
      entity: periodEntity,
      name: (texts.options || {})[option] || option,
      show_icon: false,
      show_state: false,
      tap_action: {
        action: "call-service",
        service: `${domain}.select_option`,
        data: { entity_id: periodEntity, option },
      },
      state: [{
        operator: "template",
        value: `[[[ return entity.state === '${option}'; ]]]`,
        styles: { card: [
          { background: "linear-gradient(135deg,#ffd54f,#ff9800)" },
          { border: "1px solid rgba(255,224,130,0.95)" },
          { "box-shadow": "0 0 18px rgba(255,167,38,0.55)" },
          { color: "#1b1b1b" },
        ] },
      }],
      styles: {
        card: [
          { height: "48px" },
          { "border-radius": "16px" },
          { background: "linear-gradient(135deg,rgba(255,255,255,0.07),rgba(255,255,255,0.02))" },
          { border: "1px solid rgba(255,255,255,0.14)" },
          { color: "rgba(255,255,255,0.75)" },
        ],
        name: [{ "font-size": "15px" }, { "font-weight": "700" }, { "letter-spacing": "0.5px" }, { "white-space": "nowrap" }],
      },
    })),
  };
}

// 2. Totalbrickan: stor siffra för vald period.
//   title    t.ex. "TOTAL KOSTNAD" eller "BESPARING"
//   values   { "Idag": "sensor.x_today", "24 h": ..., "7 d": ..., "Månad": ..., "År": ... }
//   unit     t.ex. "€"
//   subs     valfritt: samma nycklar, sensorer vars state visas som underrad (t.ex. kWh)
//   subUnit  enhet för underraden
export function heroCard({ periodEntity, title, values, unit = "€", subs = null, subUnit = "kWh", texts = {} }) {
  const v = JSON.stringify(values);
  const s = JSON.stringify(subs || {});
  const t = JSON.stringify({ ...PERIOD_TITLES, ...(texts.titles || {}) });
  const comma = texts.comma || ",";
  const collecting = texts.collecting || "samlar historik";
  return {
    type: "custom:button-card",
    entity: periodEntity,
    show_icon: false,
    show_label: true,
    show_state: false,
    tap_action: { action: "none" },
    triggers_update: [periodEntity, ...Object.values(values), ...Object.values(subs || {})],
    name: `[[[ const t=${t}; return '${title} · '+t[entity.state]; ]]]`,
    label: `[[[ const e=${v}[entity.state]; const x=parseFloat((states[e]||{}).state); return isNaN(x)?'–':x.toFixed(2).replace('.','${comma}')+' ${unit}'; ]]]`,
    custom_fields: {
      // Sensorn kan ha attributet partial: true (fönstret är inte fyllt än); då sägs det på underraden.
      sub: `[[[ const e=${s}[entity.state]; const c=${v}[entity.state]; const part=((states[c]||{}).attributes||{}).partial||((states[e]||{}).attributes||{}).partial; if(!e) return part?'${collecting}':''; const x=parseFloat((states[e]||{}).state); return isNaN(x)?'${collecting}':x.toFixed(1).replace('.','${comma}')+' ${subUnit}'+(part?' · ${collecting}':''); ]]]`,
    },
    styles: {
      grid: [
        { "grid-template-areas": '"n" "l" "sub"' },
        { "grid-template-columns": "1fr" },
        { "grid-template-rows": "auto auto auto" },
        { "row-gap": "2px" },
      ],
      card: [
        { padding: "14px 12px" },
        { "border-radius": "20px" },
        { background: "linear-gradient(135deg,rgba(255,213,79,0.16),rgba(255,152,0,0.06))" },
        { border: "1px solid rgba(255,213,79,0.55)" },
        { "box-shadow": "0 0 22px rgba(255,167,38,0.25)" },
      ],
      name: [{ "font-size": "12px" }, { "font-weight": "700" }, { "letter-spacing": "1.5px" }, { color: "#ffd54f" }],
      label: [{ "font-size": "34px" }, { "font-weight": "800" }, { color: "#ffffff" }, { "text-shadow": "0 0 14px rgba(255,193,7,0.55)" }],
      custom_fields: { sub: [{ "font-size": "12px" }, { color: "rgba(255,255,255,0.7)" }, { "text-align": "center" }] },
    },
  };
}

// 5. En graf som följer väljaren: fem villkorskort, ett per period.
//   kind    "live" | "daily" | "event" (se SPANS)
//   title   grafens rubrik utan period
//   chart   apexcharts-konfiguration utan graph_span och span
//           (series, yaxis, apex_config). För kind "live" läggs group_by
//           eller statistics på varje serie automatiskt.
export function periodCharts({ periodEntity, kind, title, chart, texts = {} }) {
  const suffix = { ...TITLE_SUFFIX, ...(texts.suffix || {}) };
  return PERIODS.map((period) => {
    const p = SPANS[kind][period];
    const card = {
      type: "custom:apexcharts-card",
      ...chart,
      graph_span: p.graph_span,
      header: { show: true, show_states: false, title: `${title} · ${(p.suffix && suffix[p.suffix]) || p.suffix || suffix[period]}` },
    };
    if (p.span) card.span = p.span;
    if (kind === "live") {
      card.series = chart.series.map((serie) => {
        const out = { ...serie };
        if (p.statistics) out.statistics = p.statistics;
        else if (!out.curve || out.curve !== "stepline") out.group_by = p.group;
        return out;
      });
    }
    // Grafen ligger i en vertical-stack: ett apexcharts-kort direkt i ett villkorskort fastnar
    // ibland på "laddar" när villkoret blir sant (kortet tas ur sidan och sätts tillbaka medan
    // det hämtar data). Inuti en stack startar det om rätt.
    return {
      type: "conditional",
      conditions: [{ condition: "state", entity: periodEntity, state: period }],
      card: { type: "vertical-stack", cards: [card] },
    };
  });
}

// Hela fliken i standardordning. Varje del är en lista med kort.
export function costView({ title = "Kostnad", path = "cost", icon = "mdi:cash-multiple",
  periodEntity, hero, now = [], charts = [], chartsHeading = "Förbrukning och pris", history = [], texts = {} }) {
  const sections = [{
    type: "grid",
    cards: [
      { type: "heading", heading: title, heading_style: "title", icon },
      periodSelector(periodEntity, texts),
      heroCard({ periodEntity, texts, ...hero }),
      ...now,
    ],
  }];
  if (charts.length) {
    sections.push({
      type: "grid",
      cards: [
        { type: "heading", heading: chartsHeading, heading_style: "title", icon: "mdi:chart-line" },
        ...charts.flatMap((c) => periodCharts({ periodEntity, texts, ...c })),
      ],
    });
  }
  if (history.length) {
    sections.push({
      type: "grid",
      cards: [{ type: "heading", heading: texts.history || "Historik", heading_style: "title", icon: "mdi:history" }, ...history],
    });
  }
  return { title, path, icon, type: "sections", max_columns: 2, sections };
}
