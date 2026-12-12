# Changelog

English | [简体中文](CHANGELOG.zh-CN.md)

## Unreleased

- Drain HID reports with shared input waiting, discover reconnected keyboards incrementally, and end an active hold on system resume.
- Validate trigger settings before saving so invalid configuration is not silently replaced.

- Support multiple hold-to-talk triggers at once, including Deck controls and keyboard keys.

## 0.4.1-rc.1 — Steam Deck hardware test

- Add a **Clear** button beside **Copy** for the desktop and Decky drafts; clearing does not change the clipboard.

## 0.4.0-rc.1 — Steam Deck hardware test

- Install the optional Game Mode plugin from the app after a confirmation dialog; report missing Decky, approval, file-copy, and loader-restart outcomes separately.
- Restyle the desktop controls with rounded, theme-aware buttons and a focused draft field; keep the status, draft, and actions visible in compact windows.

## 0.3.0-rc.1 — Steam Deck hardware test

- Use the Android release's X-ASR 480 ms INT8 model for local Mandarin and English dictation.
- Keep Desktop Mode's L5 and custom bindings; add a Decky panel for preview and explicit sending through the Steam keyboard.
- Install both paths together with `bash init.sh --with-decky ./deck-voice-input.zip`. Both modes share verified model files, not a process.
- Game Mode microphone, focus and text delivery still need Steam Deck hardware validation.

- Recommend `~/.local/share/steamdeck-desktop-voice-input` instead of the AppImage-oriented `~/Applications` directory, with migration instructions.

## 0.2.0 - 2026-10-24

- Install SenseVoice automatically; offer three language groups in the GUI: Common languages, Global languages (Qwen3-ASR), and More languages (Omnilingual ASR).
- Show download byte/percentage progress and preparation phases; preserve the previous model on cancellation or failure and reuse cached models.
- Prevent controller keyboard mappings from activating focused UI commands or reopening rebinding.
- Default feedback tones to off; exclude pre-activation audio and finalize before optional release tones.
- Make window X exit cleanly and bound worker shutdown for desktop-session switching.
- Add Simplified Chinese README, installation/agent guides, configuration, troubleshooting, development, cloud, roadmap, changelog, and third-party notices with reciprocal language links.

## 0.1.0 - 2026-10-24

Initial English-language open-source release under MIT.

- Native Qt desktop window, taskbar/tray integration, and per-checkout single-instance behavior.
- Repeatable install/repair script, on-demand model selection, desktop shortcut, and stop script.
- Hold-to-talk continuation across silence and 60-second segment boundaries.
- Activation-button dialog with explicit confirmation, cancellation, and worker-state restoration.
- Local streaming transducer and offline Whisper recognition; optional compatible cloud/LAN endpoints.
- Manual and agent-oriented installation guides with separate software and physical-device verification.
- Automated binding, recording-loop, installer, cloud adapter, and desktop-lifecycle checks.

The initial release incorporates earlier private development. Physical Deck observations informed the input design; the release integration checks were run on a Linux Wayland development host without Deck hardware.
