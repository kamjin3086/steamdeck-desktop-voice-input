# Product Specification

Reference: `99fc2845f706ee8a46c0e8d65f7f1b85be2983e5`, MIT. This describes the original, not the Decky extension.

## 1. Purpose and Scope
Desktop-mode voice dictation on SteamOS by holding and releasing a controller button. It is not a Steam input method, keyboard, or Game Mode application.

## 2. Product Definition (PRD)
Keep normal keyboard/mouse use and deliver dictation into the current application, including Unicode. Default local recognition requires dependencies/model once; cloud/LAN is optional. Success includes no accidental capture spill at hold boundaries and no changes to a binding until confirmed.

## 3. Users, Actors, and Use Cases
The Deck user installs from the checkout, opens the Qt window, and dictates with L5 or a configured button. Linux provides HID, evdev, uinput and microphone; KDE/Wayland provides Unicode clipboard paste.

## 4. Functional Requirements
| ID | Trigger / output / acceptance |
|---|---|
| FR-001 | Installer checks venv/model and creates Desktop/Applications entry, preserving explicit model selection and trigger. Repeat setup on a moved checkout and verify paths. |
| FR-002 | Hold configured L5 or rebound control: record speech only after activation; release finalizes. Hold across silence to emit successive segments without losing the cursor. Replay `test_hold_to_talk` and `test_audio_boundaries`. |
| FR-003 | Rebind opens capture without writing config; a confirmed candidate changes binding, a cancel preserves it. Run binding-dialog tests. |
| FR-004 | Any verified local model can drive a transcription session, with partials on streaming models. Installing a new model writes selection only after probe load succeeds; cancel/failure retains previous model. |
| FR-005 | Put finalized ASCII in editable focused target through uinput; Unicode uses clipboard and paste via KDE Klipper or wl-copy. Try English and Chinese in Kate. Unsupported app/input produces no delivery guarantee. |
| FR-006 | Close stops the worker/process group; minimize keeps it active. A repeated launch reveals the same window; stop is scoped per checkout. |
| FR-007 | Optional cloud/LAN backends send per-segment WAV to a configured OpenAI-compatible endpoint. Validate success, authentication failures and network errors with a fake HTTP service. |

## 5. Non-Functional Requirements
Keep recording PCM bounded; do not overwrite confirmed configuration on failed downloads; avoid broad name-based process kills; ship without model blobs in Git. Exact real-device audio and performance are not specified by the reference.

## 6. System Architecture
`desktop.py` owns Qt, worker and single instance; `main.py` owns capture loop and segmentation; `audio_stream.py` runs `pw-record` and uses absolute PCM offsets; `backends` implement `Session.accept/finish/cancel`; `inject.py` delivers text; `models_registry.py` verifies downloaded files in staging; `runtime.py` scopes PID/socket to checkout.

## 7. Data Model and State
`~/.config/voice-input/config.json` stores trigger and ASR selection. Default is `sensevoice`, automatic language, L5 HID report 1 byte 9 bit 7. Models live below checkout `models/`. Runtime state records process identity and a private Desktop socket. A physical hold can contain multiple ASR segments with a forward-only audio cursor.

## 8. Interfaces and Integrations
Installer `init.sh` provisions Python venv, dependencies, setup and shortcut. `run.sh` CLI contains model install/verify, bind, model smoke, and run actions. Main audio interface is 16 kHz mono PCM16. Local sherpa adapters choose native recognizer by catalog model type. Linux uinput requires device access; no root filesystem writes required.

## 9. Core Workflows
Install or repair → model staged/checksummed/probe-load → config/shortcut update → launch. Focus editor → hold → silence/release → finalize → type/paste. Rebind pauses the running worker while capturing; confirm saves, abort restores prior state.

## 10. Edge Cases and Failure Handling
No usable device or clipboard, absent microphone/tool, bad archive, failed backend load, or rejected cloud input surface errors. Canceling a model switch or binding capture must not alter the saved choice. Text already inserted mid-hold is not rolled back.

## 11. Security, Privacy, and Safety
Local recognition default; optional explicit cloud backend transfers audio to its configured endpoint. User config and recordings stay out of Git. System device permissions are prerequisites, not bypassed. Optional diagnostic transcript log must not be enabled inadvertently.

## 12. UX, Content, and Writing Style
Native Qt Desktop window and HUD, English runtime labels with Chinese documentation, explicit Confirm/Cancel, cached model reuse, app/user process ownership. No Game Mode UI at baseline.

## 13. Build, Run, and Operations
Python 3.10+ with venv, PySide6 Essentials, sherpa-onnx, Linux PipeWire/SteamOS. Commands and prerequisites: `docs/DEVELOPING.md`, `docs/AGENT_INSTALL.md`.

## 14. Testing and Verification
Reference hardware-free CI command list passed on Fedora with offscreen Qt (35 `unittest` cases plus five script suites). Real L5 signal, microphone and Unicode delivery require Steam Deck hands-on tests.

## 15. Reimplementation Plan
Preserve tested Qt/trigger/cursor/typing adapters. Add another model type at the existing local seam before extending to a separate UI adapter; prove input delivery natively in each mode.

## 16. Traceability Matrix
| IDs | Reference | Test/evidence |
|---|---|---|
| FR-001,004 | `init.sh`, `setup.py`, `models_registry.py`, `model_dialog.py` | `test_installation`, `test_model_switching` |
| FR-002,003 | `main.py`, `binding_capture.py`, `audio_stream.py` | `test_hold_to_talk`, `test_audio_boundaries`, `test_binding_dialog` |
| FR-005,006 | `inject.py`, `desktop.py`, `runtime.py` | manual injection, `test_desktop_lifecycle`, `test_desktop_regressions` |
| FR-007 | `backends/cloud_openai.py` | `test_cloud_backend.py` |

## 17. Open Questions and Unknowns
No reference hardware session was connected in the development environment; original game support absent by design. Actual device ACLs and destination input restrictions must be checked on SteamOS.
