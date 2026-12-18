// The code editor of the Wafer Fab page: CodeMirror 6 with a SUPREM4 deck mode, themed with the
// viewer's CSS variables (light and dark follow the page). Bundled by `npm run build` into
// static/vendor/codemirror.js (see README.md); the page imports createEditor from there.

import { EditorState, Compartment } from "@codemirror/state";
import {
  EditorView, keymap, lineNumbers, highlightActiveLine, highlightActiveLineGutter,
  drawSelection, highlightSpecialChars, rectangularSelection, placeholder as placeholderExt,
} from "@codemirror/view";
import { defaultKeymap, history, historyKeymap, indentWithTab } from "@codemirror/commands";
import { StreamLanguage, HighlightStyle, syntaxHighlighting, bracketMatching } from "@codemirror/language";
import { searchKeymap, highlightSelectionMatches } from "@codemirror/search";
import { autocompletion, completionKeymap, closeBrackets } from "@codemirror/autocomplete";
import { tags as t } from "@lezer/highlight";

// ---- SUPREM4 deck mode (the same classes as the recipe cards' highlighting)
const suprem = StreamLanguage.define({
  name: "suprem4",
  startState: () => ({ first: true }),
  token(stream, state) {
    if (stream.sol()) state.first = true;
    if (stream.eatSpace()) return null;
    if (stream.sol() || state.first) {
      if (stream.match("#%>")) { stream.skipToEnd(); return "deleted"; }
      if (stream.match("#%")) { stream.skipToEnd(); return "meta"; }
      if (stream.match("#|")) { stream.skipToEnd(); return "docComment"; }
      if (stream.match("#@@")) { stream.skipToEnd(); return "meta"; }
    }
    if (stream.peek() === "#" || stream.peek() === "!") { stream.skipToEnd(); return "comment"; }
    if (stream.match(/^\{\{[A-Za-z_][A-Za-z_0-9]*=[^}]*\}\}/)) return "string.special";
    if (state.first && stream.match(/^[A-Za-z][\w.]*/)) { state.first = false; return "keyword"; }
    state.first = false;
    if (stream.match(/^[A-Za-z][\w.]*(?==)/)) return "propertyName";
    if (stream.match(/^"[^"]*"?|^'[^']*'?/)) return "string";
    if (stream.match(/^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?/)) return "number";
    stream.next();
    return null;
  },
  languageData: { commentTokens: { line: "#" } },
});

const highlight = HighlightStyle.define([
  { tag: t.keyword, color: "var(--accent)", fontWeight: "600" },
  { tag: t.comment, color: "var(--muted)" },
  { tag: t.docComment, color: "color-mix(in srgb, var(--accent) 70%, var(--fg2))" },
  { tag: t.meta, color: "#f59e0b" },
  { tag: t.deleted, color: "var(--muted)", textDecoration: "line-through" },
  { tag: t.special(t.string), color: "#f59e0b", background: "color-mix(in srgb, #f59e0b 14%, transparent)" },
  { tag: t.propertyName, color: "var(--fg2)" },
  { tag: t.number, color: "color-mix(in srgb, var(--ok) 75%, var(--fg))" },
  { tag: t.string, color: "color-mix(in srgb, var(--ok) 75%, var(--fg))" },
]);

const theme = EditorView.theme({
  "&": { color: "var(--fg)", backgroundColor: "var(--bg)", fontSize: "12px", border: "1px solid var(--line2)", borderRadius: "6px" },
  "&.cm-focused": { outline: "none", borderColor: "var(--accent)" },
  ".cm-scroller": { fontFamily: 'ui-monospace, "JetBrains Mono", Menlo, Consolas, monospace', lineHeight: "1.45" },
  ".cm-content": { caretColor: "var(--accent)" },
  ".cm-cursor, .cm-dropCursor": { borderLeftColor: "var(--accent)" },
  ".cm-gutters": { backgroundColor: "var(--bg2)", color: "var(--muted)", border: "none", borderRight: "1px solid var(--line)" },
  ".cm-activeLine": { backgroundColor: "color-mix(in srgb, var(--accent) 6%, transparent)" },
  ".cm-activeLineGutter": { backgroundColor: "color-mix(in srgb, var(--accent) 10%, transparent)", color: "var(--fg2)" },
  "&.cm-focused > .cm-scroller > .cm-selectionLayer .cm-selectionBackground, .cm-selectionBackground, .cm-content ::selection":
    { backgroundColor: "color-mix(in srgb, var(--accent) 28%, transparent) !important" },
  ".cm-selectionMatch": { backgroundColor: "color-mix(in srgb, var(--accent) 14%, transparent)" },
  ".cm-panels": { backgroundColor: "var(--bg2)", color: "var(--fg)", borderColor: "var(--line)" },
  ".cm-panels input, .cm-panels button": { font: "inherit", color: "var(--fg)" },
  ".cm-textfield": { backgroundColor: "var(--bg)", border: "1px solid var(--line2)", borderRadius: "4px" },
  ".cm-button": { backgroundImage: "none", backgroundColor: "var(--bg3)", border: "1px solid var(--line2)", borderRadius: "4px" },
  ".cm-tooltip": { backgroundColor: "var(--bg2)", color: "var(--fg)", border: "1px solid var(--line2)" },
  ".cm-tooltip-autocomplete > ul > li[aria-selected]": { backgroundColor: "var(--accent2)", color: "#fff" },
  ".cm-completionDetail": { color: "var(--muted)", fontStyle: "normal", marginLeft: "1em" },
  ".cm-placeholder": { color: "var(--muted)" },
});

// completion of command names (first word) and of the parameters of the line's command
function completer(vocabulary) {
  return (context) => {
    if (!vocabulary) return null;
    const word = context.matchBefore(/[A-Za-z][\w.]*/);
    if (!word && !context.explicit) return null;
    const line = context.state.doc.lineAt(context.pos);
    const before = line.text.slice(0, (word ? word.from : context.pos) - line.from);
    if (/^\s*[#!]/.test(before)) return null;
    const from = word ? word.from : context.pos;
    if (!before.trim()) {
      return { from, options: Object.keys(vocabulary).map((name) => ({ label: name, type: "keyword" })), validFor: /^[\w.]*$/ };
    }
    const command = before.trim().split(/\s+/)[0].toLowerCase();
    const names = vocabulary[command];
    if (!names) return null;
    return { from, options: names.map((p) => ({ label: p.name, detail: p.detail || "", type: "property" })), validFor: /^[\w.]*$/ };
  };
}

/**
 * Make an editor in `parent`.
 * options: doc, firstLine (number of the first line), onChange(text), onSave(text) (Ctrl+S),
 *          onDone(text) (Ctrl+Enter), onCancel() (Escape), vocabulary {command: [{name, detail}]},
 *          placeholder, readOnly, minHeight, maxHeight
 * Gives {view, text(), set(text), focus(), insert(text), selection(), replaceRange(from, to, text),
 *        setFirstLine(n), setVocabulary(v), destroy()}.
 */
export function createEditor(parent, options = {}) {
  let vocabulary = options.vocabulary || null;
  const gutter = new Compartment();
  const keys = [];
  if (options.onSave) keys.push({ key: "Mod-s", preventDefault: true, run: (v) => { options.onSave(v.state.doc.toString()); return true; } });
  if (options.onDone) keys.push({ key: "Mod-Enter", run: (v) => { options.onDone(v.state.doc.toString()); return true; } });
  if (options.onCancel) keys.push({ key: "Escape", run: () => { options.onCancel(); return true; } });
  const size = {};
  if (options.minHeight) size[".cm-content, .cm-gutter"] = { minHeight: options.minHeight };
  if (options.maxHeight) size["&"] = { maxHeight: options.maxHeight };
  if (options.height) size["&"] = { height: options.height };
  const first = options.firstLine || 1;
  const view = new EditorView({
    parent,
    state: EditorState.create({
      doc: options.doc || "",
      extensions: [
        gutter.of(lineNumbers({ formatNumber: (n) => String(n + first - 1) })),
        highlightActiveLineGutter(), highlightSpecialChars(), history(), drawSelection(),
        EditorState.allowMultipleSelections.of(true), rectangularSelection(), bracketMatching(), closeBrackets(),
        highlightActiveLine(), highlightSelectionMatches(),
        autocompletion({ override: [(c) => completer(vocabulary)(c)], activateOnTyping: true }),
        suprem, syntaxHighlighting(highlight), theme, EditorView.theme(size),
        keymap.of([...keys, ...defaultKeymap, ...historyKeymap, ...searchKeymap, ...completionKeymap, indentWithTab]),
        EditorView.lineWrapping,
        options.placeholder ? placeholderExt(options.placeholder) : [],
        options.readOnly ? EditorState.readOnly.of(true) : [],
        EditorView.updateListener.of((u) => { if (u.docChanged && options.onChange) options.onChange(u.state.doc.toString()); }),
      ],
    }),
  });
  return {
    view,
    text: () => view.state.doc.toString(),
    set(text) { view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: text } }); },
    focus() { view.focus(); },
    // insert at the cursor, on lines of its own
    insert(text) {
      const { state } = view;
      const pos = state.selection.main.head;
      const line = state.doc.lineAt(pos);
      const atStart = pos === line.from && !line.text.trim();
      const at = atStart ? pos : line.to;
      const prefix = atStart || at === 0 ? "" : "\n";
      const block = prefix + text.replace(/\n?$/, atStart ? "\n" : "");
      view.dispatch({ changes: { from: at, insert: block }, selection: { anchor: at + block.length }, scrollIntoView: true });
      view.focus();
    },
    // the selected text (the word at the cursor when nothing is selected), and its range
    selection() {
      const { state } = view;
      let { from, to } = state.selection.main;
      if (from === to) {
        const line = state.doc.lineAt(from);
        const re = /[-+.\w]+/g;
        let m;
        while ((m = re.exec(line.text))) {
          const a = line.from + m.index, b = a + m[0].length;
          if (a <= from && from <= b) { from = a; to = b; break; }
        }
      }
      return { from, to, text: state.sliceDoc(from, to) };
    },
    replaceRange(from, to, text) {
      view.dispatch({ changes: { from, to, insert: text }, selection: { anchor: from + text.length }, scrollIntoView: true });
      view.focus();
    },
    setFirstLine(n) { view.dispatch({ effects: gutter.reconfigure(lineNumbers({ formatNumber: (k) => String(k + n - 1) })) }); },
    setVocabulary(v) { vocabulary = v; },
    destroy: () => view.destroy(),
  };
}
