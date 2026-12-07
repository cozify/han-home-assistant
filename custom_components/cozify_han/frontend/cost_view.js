// The cost view: shared building blocks for cost tabs in the dashboard strategy.
//
// Order of the tab (always the same):
//   1. heading  2. period selector  3. total card  4. current state (gauges, tiles)
//   5. charts that follow the selector  6. history tables last
//
// Texts: everything shown is English by default. `texts` (optional, to costView or to each
// function) replaces the shown texts, so the same tab works in every language:
//   { options: {today: "Today", ...},       the buttons' text (the option VALUES never change)
//     titles:  {today: "TODAY", ...},       the total card's title per period
//     suffix:  {today: "today", ...},       the end of the chart titles per period
//     collecting: "collecting history",     the line under the value while it is missing
//     history: "History",                   the heading above the history
//     comma: "." }                          the decimal separator
//
// Needs custom:button-card and custom:apexcharts-card. Without them the strategy falls back to
// built-in cards (tile + statistics-graph) in the same order.

// The options of the period select: the same keys the period sensors end with.
export const PERIODS = ["today", "24h", "7d", "month", "year"];

const PERIOD_TITLES = {
  today: "TODAY",
  "24h": "LAST 24 H",
  "7d": "LAST 7 DAYS",
  month: "THIS MONTH",
  year: "THIS YEAR",
};

const TITLE_SUFFIX = {
  today: "today", "24h": "24 h", "7d": "7 d", month: "month", year: "year",
};

// Time settings for apexcharts per period.
//   live  = power, price and the like at a fine resolution
//   daily = one bar per day (today, 24 h and 7 d all show 7 days)
//   event = one bar per event (a charging session, for example)
export const SPANS = {
  live: {
    today: { graph_span: "24h", span: { start: "day" }, group: { duration: "5min", func: "avg" } },
    "24h": { graph_span: "24h", group: { duration: "5min", func: "avg" } },
    "7d": { graph_span: "7d", group: { duration: "1h", func: "avg" } },
    month: { graph_span: "31d", span: { start: "month" }, statistics: { type: "mean", period: "hour", align: "middle" } },
    year: { graph_span: "60d", span: { end: "day", offset: "+1d" }, statistics: { type: "mean", period: "day", align: "middle" } },
  },
  daily: {
    today: { graph_span: "7d", span: { end: "day", offset: "+1d" }, suffix: "7d" },
    "24h": { graph_span: "7d", span: { end: "day", offset: "+1d" }, suffix: "7d" },
    "7d": { graph_span: "7d", span: { end: "day", offset: "+1d" } },
    month: { graph_span: "31d", span: { start: "month" } },
    year: { graph_span: "366d", span: { start: "year" } },
  },
  event: {
    today: { graph_span: "24h", span: { start: "day" } },
    "24h": { graph_span: "24h" },
    "7d": { graph_span: "7d", span: { end: "day", offset: "+1d" } },
    month: { graph_span: "31d", span: { start: "month" } },
    year: { graph_span: "366d", span: { start: "year" } },
  },
};

// 1. The period selector: five glowing buttons in a row.
// periodEntity is a select or input_select with the options in PERIODS.
export function periodSelector(periodEntity, texts = {}) {
  const domain = periodEntity.split(".")[0]; // "select" or "input_select"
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

// 2. The total card: one big number for the chosen period.
//   title    e.g. "TOTAL COST"
//   values   { today: "sensor.x_today", "24h": ..., "7d": ..., month: ..., year: ... }
//   unit     e.g. "€"
//   subs     optional: the same keys, sensors whose state is the line under the value (e.g. kWh)
//   subUnit  the unit of that line
export function heroCard({ periodEntity, title, values, unit = "€", subs = null, subUnit = "kWh", texts = {} }) {
  const v = JSON.stringify(values);
  const s = JSON.stringify(subs || {});
  const t = JSON.stringify({ ...PERIOD_TITLES, ...(texts.titles || {}) });
  const comma = texts.comma || ",";
  const collecting = texts.collecting || "collecting history";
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
      // A sensor can have the attribute partial: true (its window is not full yet); the line under says so.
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

// 5. A chart that follows the selector: five conditional cards, one per period.
//   kind    "live" | "daily" | "event" (see SPANS)
//   title   the chart's title without the period
//   chart   apexcharts configuration without graph_span and span
//           (series, yaxis, apex_config). For kind "live", group_by or statistics is added to
//           each series.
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
    // The chart sits in a vertical-stack: an apexcharts card directly in a conditional card
    // sometimes stays "loading" when the condition turns true (the card is taken out of the page
    // and put back while it fetches data). Inside a stack it restarts properly.
    return {
      type: "conditional",
      conditions: [{ condition: "state", entity: periodEntity, state: period }],
      card: { type: "vertical-stack", cards: [card] },
    };
  });
}

// The whole tab in the standard order. Each part is a list of cards.
export function costView({ title = "Cost", path = "cost", icon = "mdi:cash-multiple",
  periodEntity, hero, now = [], charts = [], chartsHeading = "Consumption and price", history = [], texts = {} }) {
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
      cards: [{ type: "heading", heading: texts.history || "History", heading_style: "title", icon: "mdi:history" }, ...history],
    });
  }
  return { title, path, icon, type: "sections", max_columns: 2, sections };
}
