import { callable, definePlugin, toaster } from "@decky/api";
import { ButtonItem, DialogButton, Navigation, PanelSection, PanelSectionRow, TextField } from "@decky/ui";
import { useEffect, useRef, useState } from "react";

type Snapshot = { phase: "idle" | "listening" | "ready" | "empty" | "error"; text: string; error: string; generation: number };
type Reply<T> = { ok: true; value: T } | { ok: false; error: string };
const prepare = callable<[], Reply<Snapshot>>("prepare");
const start = callable<[], Reply<Snapshot>>("start");
const status = callable<[], Reply<Snapshot>>("status");
const finish = callable<[], Reply<Snapshot>>("finish");
const cancel = callable<[], Reply<Snapshot | null>>("cancel");
const take = callable<[number], Reply<string>>("take");
const idle: Snapshot = { phase: "idle", text: "", error: "", generation: 0 };

function steamKeyboard() {
  const w = window as unknown as { SteamClient?: { Input?: { ControllerKeyboardSendText?(text: string): void } } };
  return w.SteamClient?.Input;
}

function DictationPanel() {
  const [state, setState] = useState(idle);
  const [draft, setDraft] = useState("");
  const [copyFeedback, setCopyFeedback] = useState("");
  const [busy, setBusy] = useState("Preparing speech model…");
  const draftField = useRef<HTMLDivElement>(null);
  const mounted = useRef(false);
  const request = useRef(false);
  const sending = useRef(false);

  async function update(call: () => Promise<Reply<Snapshot | null>>, label = "") {
    if (request.current) return;
    request.current = true;
    setBusy(label);
    try {
      const response = await call();
      if (!mounted.current) return;
      if (response.ok) {
        const next = response.value ?? idle;
        setState(next);
        if (next.phase === "ready") {
          setDraft(next.text);
          setCopyFeedback("");
        }
      } else setState({ ...idle, phase: "error", error: response.error });
    } catch {
      if (mounted.current) setState({ ...idle, phase: "error", error: "Could not reach the Decky speech worker." });
    } finally {
      request.current = false;
      if (mounted.current) setBusy("");
    }
  }

  useEffect(() => {
    mounted.current = true;
    void update(prepare, "Preparing speech model…");
    return () => {
      mounted.current = false;
      if (!sending.current) void cancel().catch(() => {});
    };
  }, []);

  useEffect(() => {
    if (state.phase !== "listening") return;
    const timer = window.setInterval(() => void update(status), 200);
    return () => window.clearInterval(timer);
  }, [state.phase]);

  async function copyDraft() {
    if (!draft.trim()) return;
    try {
      // Steam's own clipboard controls use the navigator of the field's actual CEF window.
      const clipboard = draftField.current?.ownerDocument.defaultView?.navigator.clipboard;
      if (!clipboard) throw new Error("Clipboard unavailable");
      await clipboard.writeText(draft);
      if (mounted.current) setCopyFeedback("Copied to clipboard.");
    } catch {
      if (mounted.current) setCopyFeedback("Could not copy. The text is still in the draft.");
    }
  }

  function clearDraft() {
    setDraft("");
    setCopyFeedback("");
  }

  async function send() {
    const keyboard = steamKeyboard();
    if (typeof keyboard?.ControllerKeyboardSendText !== "function" || typeof Navigation.CloseSideMenus !== "function") {
      setState({ ...state, error: "This Steam client does not expose its text input interface." });
      return;
    }
    if (request.current || state.phase !== "ready" || !draft.trim()) return;
    const textToSend = draft;
    request.current = sending.current = true;
    setBusy("Returning to the text field…");
    try {
      const result = await take(state.generation);
      if (!result.ok) throw new Error(result.error);
      if (!result.value) throw new Error("This result has expired. Record again.");
      if (!mounted.current) return;
      setState(idle);
      Navigation.CloseSideMenus();
      // Steam's side menu must give focus back before the controller keyboard sends text.
      await new Promise((resolve) => window.setTimeout(resolve, 250));
      keyboard.ControllerKeyboardSendText(textToSend);
    } catch (err) {
      toaster.toast({ title: "Voice Input", body: err instanceof Error ? err.message : "Could not send to Steam keyboard." });
      if (mounted.current) setState(idle);
    } finally {
      request.current = sending.current = false;
      if (mounted.current) setBusy("");
    }
  }

  const listening = state.phase === "listening";
  const ready = state.phase === "ready";
  const headline = busy || (listening ? "Listening…" : ready ? "Draft ready" :
    state.phase === "empty" ? "No speech detected" : state.phase === "error" ? "Voice input unavailable" : "Ready to dictate");
  const hint = busy || state.error ? null : listening ? "Pause to finish, or select Stop recording." :
    ready ? "Edit before you send, or copy the draft to keep it." : state.phase === "empty" ? "Try another recording." :
    "Speak or type here. To send elsewhere, focus its text field before opening Decky.";

  return (
    <PanelSection title="Offline dictation">
      <PanelSectionRow>
        <div role="status"><strong>{headline}</strong>{hint && <div>{hint}</div>}</div>
      </PanelSectionRow>
      {state.error && <PanelSectionRow><div role="alert" style={{ overflowWrap: "anywhere" }}>{state.error}</div></PanelSectionRow>}
      <PanelSectionRow>
        <div ref={draftField}>
          <TextField label="Draft" value={listening ? state.text : draft} disabled={listening || !!busy}
            onChange={(event) => { setDraft(event.currentTarget.value); setCopyFeedback(""); }} />
        </div>
      </PanelSectionRow>
      <PanelSectionRow>
        <ButtonItem layout="below" disabled={!!busy || (ready && !draft.trim())}
          onClick={() => ready ? void send() : void update(listening ? finish : start, listening ? "Finishing…" : "Starting microphone…")}>
          {ready ? "Send to text field" : listening ? "Stop recording" : "Start recording"}
        </ButtonItem>
      </PanelSectionRow>
      <PanelSectionRow>
        <div style={{ display: "flex", gap: "8px" }}>
          <DialogButton style={{ flex: 1, minHeight: "44px" }} disabled={!!busy || listening || !draft.trim()}
            onClick={() => void copyDraft()}>Copy</DialogButton>
          <DialogButton style={{ flex: 1, minHeight: "44px" }} disabled={!!busy || listening || !draft.trim()}
            onClick={clearDraft}>Clear</DialogButton>
        </div>
      </PanelSectionRow>
      {copyFeedback && <PanelSectionRow><div role="status">{copyFeedback}</div></PanelSectionRow>}
      {(listening || ready) && <PanelSectionRow>
        <ButtonItem layout="below" disabled={!!busy} onClick={() => {
          if (ready) setDraft("");
          setCopyFeedback("");
          void update(cancel);
        }}>Discard</ButtonItem>
      </PanelSectionRow>}
      <PanelSectionRow><small>X-ASR 480 ms · Mandarin and English</small></PanelSectionRow>
    </PanelSection>
  );
}

export default definePlugin(() => ({
  name: "Deck Voice Input",
  titleView: <>Deck Voice Input</>,
  content: <DictationPanel />,
  icon: <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
    <rect x="9" y="3" width="6" height="12" rx="3" />
    <path d="M5 11v1a7 7 0 0 0 14 0v-1m-7 8v3" />
  </svg>,
  onDismount: () => { void cancel().catch(() => {}); },
}));
