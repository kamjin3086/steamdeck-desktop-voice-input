# Decky Game Mode

English | [简体中文](zh-CN/GAME_MODE.md)

This is a hardware-test build. It uses the same Mandarin/English punctuation model and four-path decoding as the Android voice IME. It does not require a service shared across SteamOS sessions. The Qt worker and the Decky worker reuse the same files and local recognizer implementation; each user session owns its own microphone and recognizer.

## One installation for both modes

1. Install Decky Loader separately if it is not already present. Open Konsole in SteamOS Desktop Mode as your regular user.
2. Extract the test bundle to a stable location in your home directory. From inside the new directory run `bash init.sh --with-decky ./deck-voice-input.zip`. A source checkout can instead build the ZIP with `./scripts/build-decky.sh` and pass `.release/deck-voice-input.zip`. Node and pnpm are only needed to build the ZIP, not to install it.
3. The installer prepares the shared venv and a verified copy of X-ASR, makes the desktop shortcut, and copies the plugin into `~/homebrew/plugins`. Provide a different directory with `--decky-plugins-dir` if Decky is installed elsewhere. The installer may ask for sudo **only to copy the plugin** into a Decky-owned directory. It does not install Decky itself or change system/input permissions. The plugin runs as the signed-in user. Return to Game Mode; restart Steam if the plugin is not listed.

The combined command selects X-ASR in Desktop Mode but preserves an existing rear-button binding. Desktop-only `./init.sh` preserves an explicitly selected local model; use `./init.sh --model xasr` or **Change model / languages** to switch. To move the directory, rerun the combined installer to refresh both paths.

## Dictate

- **Desktop:** start **Steam Deck Voice Input** from its desktop shortcut, then hold **L5** (or the saved binding) and speak. The existing silence segmentation and typing/paste behavior is unchanged.
- **Game Mode:** first focus a field that accepts Steam's on-screen keyboard. Open `…` → Decky → **Deck Voice Input**. Select **Start recording**, speak, then pause or select **Stop recording**. Check the preview. **Send to text field** closes the side menus before invoking the same Steam controller-keyboard interface used to send text; **Discard** sends nothing. The plugin does not bind rear buttons in Game Mode.
- No audio or transcripts are written to disk by the game worker. It uses only the local model; it does not honor the Desktop cloud setting. The capture is capped at 30 seconds and discarded when the panel unmounts; unloading the plugin also stops the worker.

This doesn't grant system-wide text insertion. Steam must return focus to the target, and the game or Steam page must accept Steam keyboard text and its Unicode characters. Not all titles, Proton games, or Steam fields handle that the same way. There is no fallback to blind key injection or clipboard manipulation in Game Mode. The Steam API does not report whether the target accepted the text.

Optional X-ASR hotwords for both modes: use `asr.hotwords` in `~/.config/voice-input/config.json`, as one string with `\n` between words (e.g. `"hotwords": "Android Studio\nSteam Deck"` within the existing `asr` object). Plain Mandarin characters, English letters, digits, and spaces are accepted. Restart Desktop Voice Input after changing it; the Game Mode worker reads it again before starting.

## Deck acceptance checks

1. Install the bundle on SteamOS with Decky present. Record the SteamOS, Steam, and Decky versions. Verify the Desktop shortcut, saved L5/rebind, and one mixed-language insertion in Kate.
2. In Game Mode test an editable Steam field, then chat in a game that accepts the Steam keyboard, then a Proton title. Check English, Chinese, focus on return, no duplicate send, and whether the native keyboard itself supports the destination.
3. Test no speech, unavailable microphone, leaving the plugin while recording, double Send, and Desktop→Game→Desktop. Check the mic is released on stop/unload. Do not test in sensitive text fields.
4. After dependencies and X-ASR are installed, try both paths offline. A host-side replay or a built ZIP does not substitute for this matrix.
