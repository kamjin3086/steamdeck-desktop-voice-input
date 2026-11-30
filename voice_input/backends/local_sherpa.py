"""Local sherpa-onnx backend. Transducer models decode incrementally with throttling; Whisper models buffer audio for offline decoding."""

from __future__ import annotations

import glob
import os
import re
import time
from pathlib import Path


def export_bpe_vocab(model_dir: str) -> None:
    """Export the pinned SentencePiece weights into sherpa's text vocabulary format."""
    import sentencepiece

    path = Path(model_dir)
    model = sentencepiece.SentencePieceProcessor(model_file=str(path / "bpe.model"))
    with (path / "bpe.vocab").open("w", encoding="utf-8", newline="\n") as out:
        for i in range(model.get_piece_size()):
            out.write(f"{model.id_to_piece(i)}\t{model.get_score(i):.9g}\n")


def parse_hotwords(raw: str) -> str:
    # '/' and ':' in sherpa streams have special meanings; only accept plain phrases.
    pattern = r"[A-Za-z0-9\u3400-\u9fff]+(?:[ \t]+[A-Za-z0-9\u3400-\u9fff]+)*"
    terms = dict.fromkeys(re.sub(r"[ \t]+", " ", term) for term in
                          (line.strip() for line in raw[:1024].splitlines())
                          if 1 <= len(term) <= 64 and re.fullmatch(pattern, term))
    return "/".join(list(terms)[:32])

from .base import SAMPLE_RATE, Backend, Session, pcm16_to_float


def _pick(pattern: str) -> str | None:
    hits = sorted(glob.glob(pattern))
    return hits[0] if hits else None


def find_model_files(model_dir: str) -> dict[str, str]:
    """Find encoder, decoder, optional joiner, and tokens; prefer int8 weights."""
    frontend = _pick(os.path.join(model_dir, "conv_frontend*.onnx"))
    if frontend:
        files = {"conv_frontend": frontend,
                 "encoder": _pick(os.path.join(model_dir, "encoder.int8.onnx")),
                 "decoder": _pick(os.path.join(model_dir, "decoder.int8.onnx")),
                 "tokenizer": os.path.join(model_dir, "tokenizer")}
        missing = [k for k, v in files.items() if not v or not os.path.exists(v)]
        missing += [f"tokenizer/{f}" for f in ("vocab.json", "merges.txt", "tokenizer_config.json")
                    if not os.path.isfile(os.path.join(model_dir, "tokenizer", f))]
        if missing:
            raise FileNotFoundError(f"{model_dir} missing model files: {missing}")
        return files
    tokens = _pick(os.path.join(model_dir, "*tokens.txt"))
    single = _pick(os.path.join(model_dir, "model.int8.onnx")) or _pick(os.path.join(model_dir, "model.onnx"))
    if single and tokens:
        return {"model": single, "tokens": tokens}
    files = {
        "tokens": _pick(os.path.join(model_dir, "*tokens.txt")),
        "encoder": _pick(os.path.join(model_dir, "*encoder*.int8.onnx"))
        or _pick(os.path.join(model_dir, "*encoder*.onnx")),
        "decoder": _pick(os.path.join(model_dir, "*decoder*.int8.onnx"))
        or _pick(os.path.join(model_dir, "*decoder*.onnx")),
        "joiner": _pick(os.path.join(model_dir, "*joiner*.int8.onnx"))
        or _pick(os.path.join(model_dir, "*joiner*.onnx")),
    }
    missing = [k for k, v in files.items() if k != "joiner" and (not v or not os.path.exists(v))]
    if missing:
        raise FileNotFoundError(
            f"{model_dir} missing model files: {missing}"
        )
    return files


class SherpaSession(Session):
    def __init__(self, recognizer, streaming: bool, on_partial=None,
                 throttle: float = 0.12, debug: bool = False, clean_tags: bool = False,
                 hotwords: str = "", tail_seconds: float = 0.4):
        self.rec = recognizer
        self.streaming = streaming
        self.on_partial = on_partial
        self.throttle = throttle
        self.debug = debug
        self.clean_tags = clean_tags
        self.stream = recognizer.create_stream(hotwords) if hotwords else recognizer.create_stream()
        self.tail_seconds = tail_seconds
        self._last_decode = 0.0
        self._buffered: list[float] = []
        self._last_partial = ""

    def _decode(self) -> None:
        while self.rec.is_ready(self.stream):
            self.rec.decode_stream(self.stream)


    def accept(self, pcm: bytes) -> None:
        samples = pcm16_to_float(pcm)
        if not samples:
            return
        if not self.streaming:
            self._buffered.extend(samples)
            return
        self.stream.accept_waveform(SAMPLE_RATE, samples)
        now = time.monotonic()
        if now - self._last_decode >= self.throttle:
            self._last_decode = now
            self._decode()
            text = (self.rec.get_result(self.stream) or "").strip()
            if text and text != self._last_partial:
                self._last_partial = text
                if self.on_partial:
                    self.on_partial(text)

    def at_endpoint(self) -> bool:
        return self.streaming and self.rec.is_endpoint(self.stream)

    def finish(self) -> str:
        if self.streaming:
            self.stream.accept_waveform(SAMPLE_RATE, [0.0] * int(self.tail_seconds * SAMPLE_RATE))
            self.stream.input_finished()
            self._decode()
            return (self.rec.get_result(self.stream) or "").strip()
        self.stream.accept_waveform(SAMPLE_RATE, self._buffered)
        self.rec.decode_stream(self.stream)
        self._buffered.clear()
        text = self.stream.result.text or ""
        # SenseVoice event/language/emotion markers are metadata, not dictation.
        return (re.sub(r"<\|[^|]*\|>", "", text) if self.clean_tags else text).strip()

    def cancel(self) -> None:
        self._buffered.clear()


class LocalSherpaBackend(Backend):
    name = "local"

    def __init__(self, model_dir: str, num_threads: int = 2,
                 language: str = "auto", provider: str = "cpu",
                 debug: bool = False, model_type: str | None = None,
                 hotwords: str = "", endpoint: bool = False):
        import sherpa_onnx

        self.sherpa = sherpa_onnx
        self.model_dir = model_dir
        self.language = language
        self.debug = debug
        self.xasr = model_type == "xasr"
        self.hotwords = parse_hotwords(hotwords) if self.xasr else ""
        files = find_model_files(model_dir)
        self.streaming = bool(files.get("joiner"))
        self.kind = "online-transducer" if self.streaming else "offline"

        self.sensevoice = "model" in files and model_type != "omnilingual"
        if "conv_frontend" in files:
            self.rec = sherpa_onnx.OfflineRecognizer.from_qwen3_asr(
                conv_frontend=files["conv_frontend"], encoder=files["encoder"],
                decoder=files["decoder"], tokenizer=files["tokenizer"], max_new_tokens=256,
                num_threads=num_threads, provider=provider, debug=debug,
            )
        elif model_type == "omnilingual":
            self.rec = sherpa_onnx.OfflineRecognizer.from_omnilingual_asr_ctc(
                model=files["model"], tokens=files["tokens"],
                num_threads=num_threads, provider=provider, debug=debug,
            )
        elif self.sensevoice:
            self.rec = sherpa_onnx.OfflineRecognizer.from_sense_voice(
                model=files["model"], tokens=files["tokens"],
                num_threads=num_threads, language=language or "auto",
                use_itn=True, provider=provider, debug=debug,
            )
        elif self.streaming:
            options = ({"modeling_unit": "bpe", "bpe_vocab": os.path.join(model_dir, "bpe.vocab"),
                        "rule1_min_trailing_silence": 6.0, "rule2_min_trailing_silence": 1.5,
                        "rule3_min_utterance_length": 30.0, "max_active_paths": 4} if self.xasr else {})
            if self.xasr and not os.path.isfile(options["bpe_vocab"]):
                raise FileNotFoundError("X-ASR text vocabulary is missing. Reinstall X-ASR.")
            self.rec = sherpa_onnx.OnlineRecognizer.from_transducer(
                tokens=files["tokens"],
                encoder=files["encoder"],
                decoder=files["decoder"],
                joiner=files["joiner"],
                num_threads=num_threads,
                sample_rate=SAMPLE_RATE,
                feature_dim=80,
                decoding_method="modified_beam_search" if self.xasr else "greedy_search",
                provider=provider,
                enable_endpoint_detection=self.xasr and endpoint,
                **options,
            )
        else:
            self.rec = sherpa_onnx.OfflineRecognizer.from_whisper(
                encoder=files["encoder"],
                decoder=files["decoder"],
                tokens=files["tokens"],
                num_threads=num_threads,
                decoding_method="greedy_search",
                language="" if language == "auto" else language,
                task="transcribe",
                provider=provider,
                debug=debug,
            )

    @property
    def supports_partial(self) -> bool:
        return self.streaming

    def open_session(self, on_partial=None) -> SherpaSession:
        return SherpaSession(self.rec, self.streaming, on_partial,
                             debug=self.debug, clean_tags=self.sensevoice, hotwords=self.hotwords,
                             tail_seconds=0.8 if self.xasr else 0.4)

    def describe(self) -> str:
        mode = "streaming" if self.streaming else "offline"
        return f"local:{os.path.basename(self.model_dir)}({mode})"
