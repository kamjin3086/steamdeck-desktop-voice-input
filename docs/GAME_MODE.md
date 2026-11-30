# Decky Game Mode

English | [简体中文](zh-CN/GAME_MODE.md)

This is a hardware-test build. It uses the same Mandarin/English punctuation model and four-path decoding as the Android voice IME. It does not require a service shared across SteamOS sessions. The Qt worker and the Decky worker reuse the same files and local recognizer implementation; each user session owns its own microphone and recognizer.

## Install the Game Mode plugin

The desktop installation does **not** add a Decky plugin by default. Install the [Decky Loader](https://decky.xyz/) first, then opt in from the app:

1. Open **Steam Deck Voice Input** in Desktop Mode and expand **Settings**.
2. Select **Install Decky plugin…** and confirm. The app checks for Decky's `~/homebrew/plugins` folder before offering anything; it never installs Decky itself.
3. The installer reuses the verified X-ASR model (or downloads it), copies the plugin files, then restarts Decky Loader if it is active. If Decky runs as a system service or its folder belongs to root, Konsole opens for the Deck password; denying it writes nothing. If Decky was not running, restart the Deck.
4. Return to Game Mode and open `…` → Decky. **Deck Voice Input** should be listed. A desktop-only install shows **Decky Loader was not found** instead of silently adding nothing.

The terminal alternative remains `bash init.sh --with-decky ./deck-voice-input.zip`; build the ZIP from source with `./scripts/build-decky.sh`, or use the ZIP in the application test bundle. Use `--decky-plugins-dir` for a non-default plugin folder. Only copying into a Decky-owned folder or restarting a system Decky service uses sudo. The plugin runs as the signed-in user and gets no extra privileges.

Installing the Game Mode plugin selects X-ASR in Desktop Mode but preserves an existing rear-button binding. Desktop-only `./init.sh` preserves an explicitly selected local model; use `./init.sh --model xasr` or **Change model / languages** to switch. To move the directory, rerun the combined installer to refresh both paths.

## Dictate

- **Desktop:** start **Steam Deck Voice Input** from its desktop shortcut, then hold **L5** (or the saved binding) and speak. Click the app's **Draft** field first to test locally or compose a message. Edit the text and choose **Copy** (or Ctrl+Shift+C while editing) to copy the entire draft; **Clear** empties it (Ctrl+Z undoes). Model, binding, and recognition controls are under **Settings**; diagnostics are under **Activity log**. Dictation into other apps is unchanged.
- **Game Mode:** first focus a field that accepts Steam's on-screen keyboard. Open `…` → Decky → **Deck Voice Input**. Select **Start recording**, speak, then pause or select **Stop recording**. The result appears in the editable **Draft** field. **Copy** copies the draft without closing the panel or sending it; **Clear** empties it. **Send to text field** closes the side menus and sends the edited draft through Steam's controller keyboard; **Discard** sends nothing. The plugin does not bind rear buttons in Game Mode.
- No audio or transcripts are written to disk by the game worker. It uses only the local model; it does not honor the Desktop cloud setting. The capture is capped at 30 seconds and discarded when the panel unmounts; unloading the plugin also stops the worker.

This doesn't grant system-wide text insertion. Steam must return focus to the target, and the game or Steam page must accept Steam keyboard text and its Unicode characters. Not all titles, Proton games, or Steam fields handle that the same way. There is no fallback to blind key injection or clipboard manipulation in Game Mode. The Steam API does not report whether the target accepted the text.

Optional X-ASR hotwords for both modes: use `asr.hotwords` in `~/.config/voice-input/config.json`, as one string with `\n` between words (e.g. `"hotwords": "Android Studio\nSteam Deck"` within the existing `asr` object). Plain Mandarin characters, English letters, digits, and spaces are accepted. Restart Desktop Voice Input after changing it; the Game Mode worker reads it again before starting.

## Deck acceptance checks

1. Install the bundle on SteamOS with Decky present. Record the SteamOS, Steam, and Decky versions. Verify the Desktop shortcut, saved L5/rebind, and one mixed-language insertion in Kate.
2. In Game Mode test an editable Steam field, then chat in a game that accepts the Steam keyboard, then a Proton title. Check English, Chinese, focus on return, no duplicate send, and whether the native keyboard itself supports the destination.
3. Test no speech, unavailable microphone, leaving the plugin while recording, double Send, and Desktop→Game→Desktop. Check the mic is released on stop/unload. Do not test in sensitive text fields.
4. After dependencies and X-ASR are installed, try both paths offline. A host-side replay or a built ZIP does not substitute for this matrix.
