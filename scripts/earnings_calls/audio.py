"""Two independent offline recognizers on identical PCM. No model downloads."""

from __future__ import annotations

import datetime as dt
import importlib
import json
import os
import re
import sqlite3
import subprocess
import tempfile
from pathlib import Path

from .archive import Row, content, records, store
from .transcript import timed

MODELS = {"whisper": "FUND_WHISPER_MODEL", "qwen3": "FUND_QWEN3_MODEL"}
CRITICAL = re.compile(
    r"[-+]?\d[\d,.]*%?|\b(?:never|no|not|million|billion|decline|increase|next|quarter|year)\b",
    re.I,
)


def recognize(engine: str, path: Path, wav: str) -> list[Row]:
    if engine == "whisper":
        model = importlib.import_module("whisper").load_model(str(path))
        results = model.transcribe(wav, language="en", fp16=False, verbose=None)
        return [dict(t0_ms=round(s["start"] * 1000), text=s["text"]) for s in results["segments"]]
    torch = importlib.import_module("torch")
    model = importlib.import_module("qwen_asr").Qwen3ASRModel.from_pretrained(
        str(path), dtype=torch.float32, device_map="cpu", local_files_only=True
    )
    # Chunk long calls so that every passage has a seekable audio anchor.
    import wave

    with wave.open(wav, "rb") as stream:
        chunks: list[Row] = []
        while data := stream.readframes(30 * 16000):
            samples = (
                importlib.import_module("numpy").frombuffer(data, dtype="<i2").astype("float32")
                / 32768
            )
            result = model.transcribe(audio=(samples, 16000), language="English")
            chunks.append(dict(t0_ms=len(chunks) * 30000, text=result[0].text))
    return chunks


def _pending(db: sqlite3.Connection, audio: Row, rows: list[Row], errors: dict[str, str]) -> None:
    done = {r["model"] for r in rows if r["parent"] == audio["id"]}
    pending = [m for m in MODELS if m not in done]
    if not pending:
        return
    data = content(db, audio["sha"])
    with tempfile.TemporaryDirectory() as tmp:
        wav = str(Path(tmp) / "call.wav")
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-loglevel",
                "error",
                "-protocol_whitelist",
                "pipe",
                "-i",
                "pipe:0",
                "-vn",
                "-t",
                "14400",
                "-ac",
                "1",
                "-ar",
                "16000",
                wav,
            ],
            input=data,
            check=True,
            timeout=300,
        )
        for engine in pending:
            try:
                path = Path(os.environ[MODELS[engine]]).resolve(strict=True)
                segments = recognize(engine, path, wav)
                store(
                    db,
                    audio["symbol"],
                    audio["period"],
                    "machine",
                    audio["url"],
                    json.dumps(segments).encode(),
                    timed(segments),
                    model=engine,
                    parent=audio["id"],
                )
            except (
                KeyError,
                ImportError,
                ValueError,
                RuntimeError,
                OSError,
                TypeError,
                IndexError,
            ) as exc:
                errors[engine] = str(exc)[:240]


def transcribe(db: sqlite3.Connection, symbol: str, period: str) -> dict[str, str]:
    rows = records(db, symbol, period, dt.datetime.now(dt.UTC))
    audio = next((r for r in rows if r["kind"] == "audio"), None)
    errors: dict[str, str] = {}
    if audio and not any(r["kind"] == "issuer" for r in rows):
        try:
            _pending(db, audio, rows, errors)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            errors["audio"] = str(exc)
    return errors


def agreement(rows: list[Row]) -> str:
    if len({r["model"] for r in rows}) < 2:
        return "single" if rows else "none"
    texts = [" ".join(t["text"] for t in json.loads(r["turns"])).casefold() for r in rows]
    if len({tuple(CRITICAL.findall(text)) for text in texts}) > 1:
        return "check numbers, units, polarity or timing"
    return "same words" if len(set(texts)) == 1 else "check wording"
