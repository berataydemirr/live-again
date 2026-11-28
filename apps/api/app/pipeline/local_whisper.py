"""Türkçe konuşmayı önceden kurulmuş whisper.cpp modeliyle çevrimdışı yazıya döker."""

import shutil
import subprocess
from pathlib import Path

from app.core.config import get_settings


def available() -> bool:
    """Bu sunucuda yerel döküm (whisper.cpp ve model dosyası) kurulu mu."""
    model = get_settings().whisper_model
    return (
        bool(model)
        and Path(model).is_file()
        and shutil.which(get_settings().whisper_cli) is not None
    )


def transcribe(audio: Path) -> str:
    settings = get_settings()
    model = settings.whisper_model
    if not model or not Path(model).is_file():
        raise ValueError("Yerel döküm için WHISPER_MODEL ile çok dilli bir model dosyası seçin.")
    try:
        result = subprocess.run(
            [settings.whisper_cli, "-m", model, "-l", "tr", "-nt", "-np", "-f", str(audio)],
            capture_output=True,
            encoding="utf-8",
            check=True,
            timeout=600,
        )
    except FileNotFoundError as exc:
        raise ValueError("whisper-cli bulunamadı. WHISPER_CLI yolunu kontrol edin.") from exc
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise ValueError("Yerel Whisper ses kaydını işleyemedi.") from exc
    return result.stdout.strip()
