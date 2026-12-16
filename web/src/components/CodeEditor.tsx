import { defaultKeymap, indentWithTab } from "@codemirror/commands";
import { python } from "@codemirror/lang-python";
import { HighlightStyle, syntaxHighlighting } from "@codemirror/language";
import { EditorState } from "@codemirror/state";
import { EditorView, keymap } from "@codemirror/view";
import { tags } from "@lezer/highlight";
import { basicSetup } from "codemirror";
import { useEffect, useRef } from "react";

// Night shift colors for code: the same palette as the rest of the app.
const theme = EditorView.theme(
  {
    "&": {
      backgroundColor: "var(--sunk)",
      color: "var(--ink)",
      fontSize: "14px",
      border: "1px solid var(--line)",
      borderRadius: "12px",
      overflow: "hidden",
    },
    "&.cm-focused": { outline: "2px solid var(--brand)", outlineOffset: "2px" },
    ".cm-content": {
      fontFamily: "var(--font-mono)",
      caretColor: "var(--brand)",
      padding: "12px 0",
    },
    ".cm-scroller": { fontFamily: "var(--font-mono)", lineHeight: "1.6", minHeight: "320px" },
    ".cm-gutters": { backgroundColor: "var(--sunk)", color: "var(--muted)", border: "none" },
    ".cm-activeLine, .cm-activeLineGutter": { backgroundColor: "var(--brand-wash)" },
    ".cm-cursor": { borderLeftColor: "var(--brand)" },
    "&.cm-focused .cm-selectionBackground, .cm-selectionBackground, ::selection": {
      backgroundColor: "rgba(43, 214, 154, 0.25)",
    },
    ".cm-matchingBracket": { backgroundColor: "rgba(43, 214, 154, 0.2)", outline: "none" },
    ".cm-tooltip": { backgroundColor: "var(--surface-2)", border: "1px solid var(--line-strong)" },
    ".cm-panels": { backgroundColor: "var(--surface)", color: "var(--ink)" },
  },
  { dark: true },
);

const highlight = HighlightStyle.define([
  { tag: [tags.keyword, tags.controlKeyword, tags.operatorKeyword], color: "#b49cff" },
  { tag: [tags.string, tags.special(tags.string)], color: "#ffc857" },
  { tag: [tags.number, tags.bool, tags.null], color: "#ff9e7a" },
  { tag: [tags.comment], color: "#7f978d", fontStyle: "italic" },
  {
    tag: [tags.function(tags.definition(tags.variableName)), tags.definition(tags.className)],
    color: "#2bd69a",
  },
  { tag: [tags.function(tags.variableName)], color: "#8fe8c6" },
  { tag: [tags.typeName, tags.className], color: "#7cc7ff" },
]);

/** A Python editor. Tab indents; Escape then Tab moves focus on. `onRun` is Ctrl/Cmd+Enter. */
export function CodeEditor({
  value,
  onChange,
  onRun,
  label,
}: {
  value: string;
  onChange: (value: string) => void;
  onRun?: () => void;
  label: string;
}) {
  const host = useRef<HTMLDivElement>(null);
  const view = useRef<EditorView | null>(null);
  // The latest callbacks, without rebuilding the editor when they change.
  const handlers = useRef({ onChange, onRun });
  handlers.current = { onChange, onRun };

  useEffect(() => {
    const editor = new EditorView({
      parent: host.current!,
      state: EditorState.create({
        doc: value,
        extensions: [
          keymap.of([
            {
              key: "Mod-Enter",
              run: () => {
                handlers.current.onRun?.();
                return true;
              },
            },
            indentWithTab,
            ...defaultKeymap,
          ]),
          basicSetup,
          python(),
          theme,
          syntaxHighlighting(highlight),
          EditorView.contentAttributes.of({ "aria-label": label }),
          EditorView.updateListener.of((update) => {
            if (update.docChanged) handlers.current.onChange(update.state.doc.toString());
          }),
        ],
      }),
    });
    view.current = editor;
    return () => editor.destroy();
    // Built once per label: `value` syncs through the effect below.
  }, [label]);

  // A change from outside (Reset, a loaded draft) replaces the text.
  useEffect(() => {
    const editor = view.current;
    if (editor && editor.state.doc.toString() !== value) {
      editor.dispatch({ changes: { from: 0, to: editor.state.doc.length, insert: value } });
    }
  }, [value]);

  return <div ref={host} className="code-editor" />;
}
