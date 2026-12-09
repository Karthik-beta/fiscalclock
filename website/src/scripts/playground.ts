// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
import { defaultKeymap, history as editHistory, historyKeymap } from "@codemirror/commands";
import { json } from "@codemirror/lang-json";
import { bracketMatching, HighlightStyle, syntaxHighlighting } from "@codemirror/language";
import { EditorState, StateEffect, StateField, type Extension } from "@codemirror/state";
import { Decoration, EditorView, keymap, lineNumbers, type DecorationSet } from "@codemirror/view";
import { tags } from "@lezer/highlight";
import type { ErrorObject, FiscalCalendar, Location, Period } from "fiscalclock";
import type { Example } from "../lib/examples";
import { formatJson } from "../lib/json-format";
import { LOAD_FAILED, LOAD_FAILED_HINT } from "../lib/lookup";
import { decodeState, encodeState, hasState, type PlaygroundState } from "../lib/playground-state";
import { renderYearStrip } from "../lib/year-strip";
import { rangeForPath, type Range } from "./json-path";
import { addScrollHint } from "./strip-hint";

/** Where an error's `path` points: into the definition, or at one of the inputs beside it. */
type ErrorSource = "definition" | "date" | "year";
interface ShownError extends ErrorObject {
  source: ErrorSource;
}

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const root = document.querySelector<HTMLElement>(".playground")!;
const examples: Example[] = JSON.parse($("pg-examples").textContent!);
const exampleText = (e: Example) => formatJson(e.definition, 60);
const fallback: PlaygroundState = {
  definition: exampleText(examples[0]!),
  date: root.dataset.exampleDate!,
  year: Number(root.dataset.exampleYear),
};

const exampleSelect = $<HTMLSelectElement>("pg-example");
const exampleSource = $("pg-example-source");
const dateInput = $<HTMLInputElement>("pg-date");
const yearInput = $<HTMLInputElement>("pg-year");
const notice = $("pg-notice");
const errorsBox = $("pg-errors");
const statusBox = $("pg-status");
const locationBox = $("pg-location");
const stripBox = $("pg-strip");
const stripHeading = $("pg-strip-heading");
const download = $("pg-download");
/** The calendar and fiscal year the strip shows, which the download button exports. */
let shownYear: { cal: FiscalCalendar; year: Period } | undefined;

// A failed load replaces "Loading fiscalclock…" with a message, then stops the script, so nothing runs without the library.
const fc = await import("fiscalclock").catch((error: unknown) => {
  locationBox.replaceChildren(el("p", { class: "pg-hint" }, `${LOAD_FAILED}. ${LOAD_FAILED_HINT}`));
  throw error;
});

const setErrorRanges = StateEffect.define<Range[]>();
const errorMarks = StateField.define<DecorationSet>({
  create: () => Decoration.none,
  update(marks, tr) {
    for (const e of tr.effects) {
      if (e.is(setErrorRanges)) {
        return Decoration.set(e.value.filter((r) => r.to > r.from).map((r) => Decoration.mark({ class: "cm-fc-error" }).range(r.from, r.to)), true);
      }
    }
    return marks.map(tr.changes);
  },
  provide: (field) => EditorView.decorations.from(field),
});

const theme: Extension = [
  EditorView.theme({
    "&": {
      color: "var(--fc-color-code-text)",
      backgroundColor: "var(--fc-color-code-bg)",
      border: "var(--fc-border-width-thin) solid var(--fc-color-border-default)",
      borderRadius: "var(--fc-radius-md)",
      fontSize: "var(--fc-type-code-font-size)",
    },
    "&.cm-focused": { outline: "var(--fc-border-width-thick) solid var(--fc-color-focus-ring)", outlineOffset: "2px" },
    ".cm-scroller": { fontFamily: "var(--fc-type-code-font-family)", lineHeight: "var(--fc-type-code-line-height)", minHeight: "22rem" },
    ".cm-content": { caretColor: "var(--fc-color-text-default)" },
    ".cm-cursor": { borderLeftColor: "var(--fc-color-text-default)" },
    ".cm-gutters": { backgroundColor: "var(--fc-color-code-bg)", color: "var(--fc-color-text-muted)", border: "none" },
    "&.cm-focused .cm-selectionBackground, .cm-selectionBackground, ::selection": { backgroundColor: "var(--fc-color-bg-accent-subtle)" },
    ".cm-matchingBracket": { outline: "var(--fc-border-width-thin) solid var(--fc-color-border-strong)", backgroundColor: "transparent" },
    ".cm-fc-error": {
      textDecoration: "underline wavy var(--fc-color-status-danger)",
      textDecorationSkipInk: "none",
      textUnderlineOffset: "3px",
    },
  }),
  syntaxHighlighting(
    HighlightStyle.define([
      { tag: tags.propertyName, color: "var(--fc-color-code-keyword)" },
      { tag: tags.string, color: "var(--fc-color-code-string)" },
      { tag: [tags.number, tags.bool, tags.null], color: "var(--fc-color-code-text)" },
    ]),
  ),
];

const editor = new EditorView({
  parent: $("pg-editor"),
  state: EditorState.create({
    doc: "",
    extensions: [
      lineNumbers(),
      EditorView.lineWrapping,
      editHistory(),
      bracketMatching(),
      json(),
      errorMarks,
      theme,
      // No indentWithTab: Tab and Shift+Tab move focus in and out of the editor.
      keymap.of([...defaultKeymap, ...historyKeymap]),
      EditorView.contentAttributes.of({ "aria-labelledby": "pg-definition-heading", "aria-describedby": "pg-editor-hint" }),
      EditorView.updateListener.of((u) => {
        if (u.docChanged) schedule({ followDate: false });
      }),
    ],
  }),
});

function setDefinition(text: string): void {
  editor.dispatch({ changes: { from: 0, to: editor.state.doc.length, insert: text } });
}

function readState(): PlaygroundState {
  return { definition: editor.state.doc.toString(), date: dateInput.value.trim(), year: Number(yearInput.value) };
}

function applyState(state: PlaygroundState): void {
  setDefinition(state.definition);
  dateInput.value = state.date;
  yearInput.value = String(state.year);
}

function loadFromUrl(): void {
  notice.textContent = "";
  try {
    // Without a fragment, keep a date or year typed while the page was still loading.
    const typed = { date: dateInput.value.trim() || fallback.date, year: Number(yearInput.value) || fallback.year };
    applyState(decodeState(location.hash) ?? { ...fallback, ...typed });
  } catch {
    notice.textContent = "The playground state in this link could not be read, so the first example is shown instead.";
    applyState(fallback);
  }
  pendingFollowDate = false;
  flush();
}

/** `replaceState` throws a SecurityError when called too frequently (https://developer.mozilla.org/en-US/docs/Web/API/History/replaceState#exceptions); the address then keeps its last value. */
function writeUrl(state: PlaygroundState): void {
  const url = encodeState(state);
  try {
    history.replaceState(null, "", url);
  } catch (e) {
    if (!(e instanceof DOMException && e.name === "SecurityError")) throw e;
  }
}

let timer: number | undefined;
let pendingFollowDate = false;
/**
 * Renders 200 ms after the last edit, so a screen reader hears the outcome once typing pauses.
 * The address updates at once, so a reload or a copied link never loses what was typed.
 */
function schedule({ followDate }: { followDate: boolean }): void {
  writeUrl(readState());
  pendingFollowDate ||= followDate;
  clearTimeout(timer);
  timer = window.setTimeout(flush, 200);
}

function flush(): void {
  clearTimeout(timer);
  const follow = pendingFollowDate;
  pendingFollowDate = false;
  render({ followDate: follow });
}

function el<K extends keyof HTMLElementTagNameMap>(tag: K, attrs: Record<string, string> = {}, ...kids: (Node | string)[]): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  node.append(...kids);
  return node;
}

const time = (date: string) => el("time", { datetime: date }, date);

function attempt<T>(source: ErrorSource, errors: ShownError[], run: () => T): T | undefined {
  try {
    return run();
  } catch (e) {
    if (!(e instanceof fc.FiscalclockError)) throw e;
    errors.push(...e.errors.map((err) => ({ ...err, source })));
    return undefined;
  }
}

function render({ followDate }: { followDate: boolean }): void {
  const state = readState();
  syncExampleSelect(state.definition);

  const errors: ShownError[] = [];
  // Building the calendar reports the same errors as `validate`, so the definition is parsed once.
  const cal = attempt("definition", errors, () => new fc.FiscalCalendar(state.definition));
  const here = cal && attempt("date", errors, () => cal.locate(state.date));
  if (followDate && here && here.year.year !== state.year) {
    yearInput.value = String(here.year.year);
    state.year = here.year.year;
  }
  writeUrl(state);

  showLocation(cal, here, state);
  showStrip(cal, here, state, errors);
  showErrors(errors);
  announce(errors.length > 0 ? errorSummary(errors) : cal && here ? locationSummary(cal, here) : "");
}

function whereText(e: ShownError): string | null {
  if (e.source === "date") return "in the date you entered";
  if (e.source === "year") return "in the fiscal year you entered";
  return e.path === "" ? "in the whole definition" : null;
}

const MAX_ANNOUNCED_ERRORS = 3;
function errorSummary(errors: ShownError[]): string {
  const named = errors.slice(0, MAX_ANNOUNCED_ERRORS).map((e) => `${e.code} ${whereText(e) ?? `at ${e.path}`}`);
  const rest = errors.length - named.length;
  if (rest > 0) named.push(`and ${rest} more`);
  return `fiscalclock reported ${errors.length === 1 ? "1 error" : `${errors.length} errors`}: ${named.join(", ")}.`;
}

function locationSummary(cal: FiscalCalendar, here: Location): string {
  const labels = (["year", "quarter", "period", "week"] as const).map((level) => labelOf(cal, here[level]).textContent);
  return `${here.date} is in ${labels.join(", ")}.`;
}

/**
 * The status region speaks only when the outcome changes, so a pause in typing that
 * leaves the same errors says nothing. The first render sets the baseline silently.
 */
let announced: string | null = null;
function announce(summary: string): void {
  if (summary === announced) return;
  if (announced !== null) statusBox.textContent = summary;
  announced = summary;
}

let shownErrorsKey = JSON.stringify([]);
function showErrors(errors: ShownError[]): void {
  dateInput.setAttribute("aria-invalid", String(errors.some((e) => e.source === "date")));
  yearInput.setAttribute("aria-invalid", String(errors.some((e) => e.source === "year")));
  const ranges = errors.map((e) => (e.source === "definition" ? rangeForPath(editor.state, e.path) : null));
  editor.dispatch({ effects: setErrorRanges.of(ranges.filter((r): r is Range => r !== null)) });

  // Rebuilding an unchanged list would move focus off a path button and churn the DOM on every keystroke.
  const key = JSON.stringify(errors.map((e, i) => [e.source, e.code, e.path, e.message, e.hint ?? null, ranges[i] !== null]));
  if (key === shownErrorsKey) return;
  shownErrorsKey = key;
  if (errors.length === 0) {
    errorsBox.replaceChildren();
    return;
  }
  const items = errors.map((e, i) => {
    const where = whereText(e);
    const pathNode = where
      ? el("span", {}, where)
      : ranges[i]
        ? el("button", { type: "button", class: "pg-path", "data-path": e.path }, el("code", {}, e.path))
        : el("code", {}, e.path);
    const item = el("li", {}, el("div", { class: "pg-error-head" }, el("code", { class: "pg-error-code" }, e.code), pathNode), el("p", {}, e.message));
    if (e.hint) item.append(el("p", { class: "pg-hint-text" }, `Hint: ${e.hint}`));
    return item;
  });
  const heading = errors.length === 1 ? "fiscalclock reported 1 error" : `fiscalclock reported ${errors.length} errors`;
  errorsBox.replaceChildren(el("p", { class: "pg-errors-heading" }, heading), el("ul", {}, ...items));
}

errorsBox.addEventListener("click", (event) => {
  const button = (event.target as Element).closest<HTMLButtonElement>("button.pg-path");
  if (!button) return;
  // Resolved on click: edits since the list was drawn may have moved the text.
  const range = rangeForPath(editor.state, button.dataset.path!);
  if (!range) return;
  editor.dispatch({ selection: { anchor: range.from, head: range.to }, scrollIntoView: true });
  editor.focus();
});

function labelOf(cal: FiscalCalendar, period: Period): Node {
  try {
    return document.createTextNode(cal.format(period));
  } catch (e) {
    if (!(e instanceof fc.FiscalclockError)) throw e;
    return el("span", { class: "pg-label-missing" }, `none (${e.code})`);
  }
}

function showLocation(cal: FiscalCalendar | undefined, here: Location | undefined, state: PlaygroundState): void {
  if (!cal || !here) {
    locationBox.replaceChildren(el("p", { class: "pg-hint" }, "Results appear here once the definition and the date are valid."));
    return;
  }
  const rows = (["year", "quarter", "period", "week"] as const).map((level) => {
    const p = here[level];
    return el(
      "tr",
      {},
      // The level and its label share a cell, so the table fits a phone's width.
      el("th", { scope: "row" }, el("span", { class: "pg-level" }, level), " ", el("span", { class: "pg-label" }, labelOf(cal, p))),
      el("td", {}, "[", time(p.start), ", ", time(p.end_exclusive), ")"),
      el("td", {}, time(p.last_day)),
      el("td", {}, p.weeks === null ? `${p.days} days` : `${p.weeks}`),
    );
  });
  const head = el("tr", {}, ...["Level and label", "[start, end_exclusive)", "Last day", "Weeks"].map((h) => el("th", { scope: "col" }, h)));
  locationBox.replaceChildren(
    el("div", { class: "pg-table-scroll", tabindex: "0", role: "group", "aria-label": `Where ${state.date} falls; scrolls sideways` }, el("table", {}, el("caption", { class: "sr-only" }, `Where ${state.date} falls`), el("thead", {}, head), el("tbody", {}, ...rows))),
    el(
      "p",
      { class: "pg-day" },
      `Day ${here.day_of_year} of the year, ${here.day_of_quarter} of the quarter, ${here.day_of_period} of the period and ${here.day_of_week} of the week.`,
    ),
  );
}

function showStrip(cal: FiscalCalendar | undefined, here: Location | undefined, state: PlaygroundState, errors: ShownError[]): void {
  stripHeading.textContent = "The fiscal year, to scale";
  shownYear = undefined;
  download.hidden = true;
  if (!cal) {
    stripBox.replaceChildren();
    return;
  }
  const year = attempt("year", errors, () => cal.period("year", state.year));
  if (!year) {
    stripBox.replaceChildren();
    return;
  }
  shownYear = { cal, year };
  download.hidden = false;
  const periods = cal.children(year, "period");
  const quarters = cal.children(year, "quarter");
  const label = attempt("year", [], () => cal.format(year)) ?? `Fiscal year ${year.year}`;
  const inYear = here?.year.year === year.year;
  const svg = renderYearStrip(periods, {
    id: "pg-strip-svg",
    title: `${label}: ${year.days} days${year.weeks === null ? "" : `, ${year.weeks} weeks`}`,
    quarters,
    highlight: inYear ? here!.period.index! : undefined,
    marker: inYear ? { date: here!.date, dayOfYear: here!.day_of_year } : undefined,
  });
  stripHeading.textContent = `Fiscal year ${state.year}, to scale`;
  const scroller = el("div", { class: "strip-scroll", tabindex: "0", role: "group", "aria-label": `${label}, drawn to scale; scrolls sideways` });
  scroller.innerHTML = svg;
  const note = inYear
    ? `The outlined period holds ${here!.date}, marked by the vertical line.`
    : here
      ? `${here.date} is in fiscal year ${here.year.year}, so it is not marked here.`
      : "";
  stripBox.replaceChildren(scroller, el("p", { class: "pg-hint" }, note));
  addScrollHint(scroller);
  // On a narrow screen, bring the marked date into view.
  const marker = scroller.querySelector<SVGRectElement>("[data-marker]");
  if (marker) scroller.scrollLeft = marker.x.baseVal.value - scroller.clientWidth / 2;
}

function syncExampleSelect(text: string): void {
  const match = examples.find((e) => exampleText(e) === text);
  exampleSelect.value = match?.name ?? "";
  exampleSource.replaceChildren();
  if (match) {
    exampleSource.append(match.description, " ", el("a", { href: match.url }, "Source"), ".");
  }
}

exampleSelect.addEventListener("change", () => {
  const example = examples.find((e) => e.name === exampleSelect.value);
  if (!example) return;
  setDefinition(exampleText(example));
  pendingFollowDate = true;
  flush();
});

dateInput.addEventListener("input", () => schedule({ followDate: true }));
$("pg-download-button").addEventListener("click", () => {
  if (!shownYear) return;
  const { cal, year } = shownYear;
  const csv = cal.dimensionCsv(year.start, year.end_exclusive);
  const link = el("a", { href: URL.createObjectURL(new Blob([csv], { type: "text/csv" })), download: `fiscal-year-${year.year}-dimension.csv` });
  link.click();
  // Revoking in the same task can cancel the download in some browsers.
  setTimeout(() => URL.revokeObjectURL(link.href));
});
yearInput.addEventListener("input", () => schedule({ followDate: false }));

$("pg-copy").addEventListener("click", async () => {
  const status = $("pg-copy-status");
  flush();
  try {
    await navigator.clipboard.writeText(new URL(encodeState(readState()), location.href).href);
    status.textContent = "Link copied.";
  } catch {
    status.textContent = "Copying failed. Copy the address from the address bar instead.";
  }
});

window.addEventListener("hashchange", () => {
  // A link to another part of the page, such as the skip link, must not replace what was typed.
  if (hasState(location.hash)) loadFromUrl();
});
loadFromUrl();
