# X-ASR + Decky rebuild / 双模式改造

Reference `99fc2845f706ee8a46c0e8d65f7f1b85be2983e5`: [SPEC.md](SPEC.md). Test/install instructions: [English](docs/GAME_MODE.md) | [简体中文](docs/zh-CN/GAME_MODE.md).

## Decision

One installation, two session adapters. Keep Desktop Mode's existing Qt window, L5/rebind, capture cursor, segmentation, and KDE/uinput insertion. Add a Decky panel and a short JSON-line child-process interface using the same virtual environment, `AudioStream` and `LocalSherpaBackend`. Share verified files and hotwords, not a cross-session daemon or device permissions. This adds less code and deployment complexity than two full projects. No cross-mode memory optimization, in-game rear-button hook, cloud backend in Decky, or arbitrary game clipboard/key fallback.

Use the exact Android model artifact (480 ms INT8 Mandarin/English Zipformer with punctuation, `2026-06-05`) and sherpa-onnx 1.13.8. SHA-256 archive, weights and derived vocabulary are pinned. Default for new Desktop installs; explicit combined installation selects it without editing a saved binding. Existing optional Desktop models remain. Reference Android project `f4fe4576e20d69480b0a8684b00952efdbe176a8` and its `XAsrEngine.kt` informed 4-path modified beam, SentencePiece, padded finish and endpoint settings. No Android code is needed on Deck.

Upstream interface references: [Decky template](https://github.com/SteamDeckHomebrew/decky-plugin-template/tree/b75c4e98065dd05e8edf29b38c5b8766bdf1687d); [Decky sandbox](https://github.com/SteamDeckHomebrew/decky-loader/blob/a1bb3f74d3eb6e3612c6ba3cbfffc2c59980ead0/backend/decky_loader/plugin/sandboxed_plugin.py) (`flags: []` runs as the host user); [Steam Input interface](https://github.com/SteamDeckHomebrew/decky-frontend-lib/blob/6d261d9d3404b5e5b8d6a33b0d4db7ddf43d7c8e/src/globals/steam-client/Input.ts) (`ControllerKeyboardSendText`). After explicit user confirmation the plugin closes Steam side menus and invokes the controller keyboard; the native API does not acknowledge insertion. Verify on real SteamOS before claiming that focus and Unicode delivery work in Game Mode.

## Verification

- Baseline: 35 hardware-free `unittest` cases plus five direct-script suites passed on Fedora. Current implementation: 41 `unittest` cases and the same five suites passed. The original GUI and binding tests remained offscreen; no physical HID was injected.
- Verified pinned archive extraction and exact weight/derived vocabulary checks; real sherpa-onnx decoded synthetic Mandarin/English PCM with and without hotwords. The Game Mode state machine emitted a partial before endpoint and provided its final exactly once. This demonstrates the model works, not that it matches human-speech accuracy on Android or real-time performance on Deck.
- One-install test tar and embedded Decky ZIP built using pnpm typecheck + Rollup. In a temporary home and plugin directory, ran the packaged installer with verified cached assets; it created the Qt shortcut and copied the unprivileged Decky plugin, then reported the expected missing Steam Deck controller. Invoked the installed Python plugin adapter: real child process and model, replacing only the `pw-record` source with a paced prerecorded PCM producer. Observed partial, endpoint, one-use final, cancellation, and process shutdown.
- Not run on a Steam Deck here: real L5/Unicode paste, Decky QAM mount and controller navigation, PipeWire routing in Game Mode, Steam/Proton text acceptance, and mode switch. Use the hardware matrix above before publishing a stable release.

## 中文摘要

两种模式共用模型、识别代码与可选热词，但不共用进程：桌面沿用 L5，游戏模式经 Decky 录音与预览，用户确认后交给 Steam 屏幕键盘的文本接口。未改系统设备权限、未做内存优化。开发机已验证一次安装的文件落地、真实 X-ASR 回放和 Decky 后端事务；实际游戏输入与焦点还需要真机验证。
