from __future__ import annotations

import base64
import json
import logging
import time
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import List, Protocol

import google.genai as genai

from .config import AppConfig
from .utils import ContentDescription


logger = logging.getLogger(__name__)

# Default models to use when GEMINI_MODELS is not set in .env.
# Use Gemini API model IDs (not the Vertex \"-002\" variants).
DEFAULT_FALLBACK_MODELS = [
    "gemini-1.5-flash",
    "gemini-1.5-pro",
]

QUOTA_HELP = (
    "Gemini free-tier quota is exhausted for this API key's project. "
    "Fix: Go to https://aistudio.google.com/apikey → Create API key → "
    "choose 'Create API key in new project' (not an existing project). "
    "Put the new key in .env as GEMINI_API_KEY. "
    "See https://ai.google.dev/gemini-api/docs/rate-limits"
)


class DescriptionModel(Protocol):
    def describe(
        self, media_paths: List[Path], prompt: str
    ) -> ContentDescription:
        ...


def _is_quota_error(exc: BaseException) -> bool:
    s = str(exc)
    return "429" in s or "RESOURCE_EXHAUSTED" in s or "quota" in s.lower()


def _is_model_not_found(exc: BaseException) -> bool:
    s = str(exc)
    return "404" in s or "NOT_FOUND" in s or "not found" in s.lower()


@dataclass
class GeminiDescriptionModel:
    """Generates visual descriptions using Google Gemini with model fallback."""

    config: AppConfig

    def __post_init__(self) -> None:
        self._client = genai.Client(api_key=self.config.gemini_api_key)
        if self.config.gemini_models:
            self._model_list = [m.strip() for m in self.config.gemini_models.split(",") if m.strip()]
        else:
            self._model_list = list(DEFAULT_FALLBACK_MODELS)

    def _upload_files(self, media_paths: List[Path]) -> list:
        """Upload all media files once and wait for each to become ACTIVE."""
        files = []
        for media_path in media_paths:
            logger.info("Uploading media to Gemini: %s", media_path.name)
            file_obj = self._client.files.upload(file=str(media_path))

            name = getattr(file_obj, "name", None)
            if name:
                for _ in range(15):
                    file_status = self._client.files.get(name=name)
                    state = getattr(file_status, "state", None)
                    logger.debug("Gemini file %s state: %s", name, state)
                    if state == "ACTIVE":
                        break
                    if state in {"ERROR", "FAILED"}:
                        raise RuntimeError(f"Uploaded file {name} entered error state: {state}")
                    time.sleep(2)

            files.append(file_obj)
        return files

    def _generate_with_model(self, model_name: str, prompt: str, files: list) -> str:
        """Single attempt: call the model. No retries (caller handles 429 by trying next model)."""
        logger.info("Calling Gemini model %s", model_name)
        response = self._client.models.generate_content(
            model=model_name,
            contents=[prompt, *files],
        )
        return response.text or ""

    def _generate(self, prompt: str, files: list) -> str:
        """Try each model in order. On 429 or 404 try next. If all 429, wait 70s and retry once (RPM)."""
        last_quota_exc = None
        for retry_round in range(2):
            for model_name in self._model_list:
                try:
                    return self._generate_with_model(model_name, prompt, files)
                except Exception as exc:  # noqa: BLE001
                    if _is_quota_error(exc):
                        last_quota_exc = exc
                        logger.warning(
                            "Model %s returned 429. Trying next model...", model_name
                        )
                        continue
                    if _is_model_not_found(exc):
                        logger.warning(
                            "Model %s not found (404). Trying next model...", model_name
                        )
                        continue
                    raise
            if retry_round == 0 and last_quota_exc is not None:
                logger.warning("All models returned 429. Waiting 70 seconds then retrying once (rate limit). Press Ctrl+C to stop.")
                try:
                    time.sleep(70)
                except KeyboardInterrupt:
                    logger.info("Wait cancelled by user.")
                    raise SystemExit(0)
        raise RuntimeError(QUOTA_HELP) from last_quota_exc

    def describe(
        self, media_paths: List[Path], prompt: str
    ) -> ContentDescription:
        """Upload media, call Gemini (with fallback models), return description."""
        files = self._upload_files(media_paths)

        try:
            raw_text = self._generate(prompt, files)
        except RuntimeError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.error("Gemini call failed: %s", exc)
            raise

        return ContentDescription(description=raw_text)


# --- OpenAI Vision (alternative to Gemini, free trial at https://platform.openai.com) ---

def _path_is_video(p: Path) -> bool:
    return p.suffix.lower() in (".mp4", ".mov", ".avi", ".webm", ".mkv")


def _image_to_base64_data_url(path: Path) -> str:
    """Read image file and return data URL for OpenAI (e.g. data:image/jpeg;base64,...)."""
    raw = path.read_bytes()
    ext = path.suffix.lower()
    mime = "image/jpeg"
    if ext in (".png",):
        mime = "image/png"
    elif ext in (".gif",):
        mime = "image/gif"
    elif ext in (".webp",):
        mime = "image/webp"
    b64 = base64.standard_b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _video_first_frame_to_base64_data_url(path: Path) -> str:
    """Extract first frame of video and return data URL. Requires imageio and imageio-ffmpeg."""
    try:
        import imageio
    except ImportError:
        raise RuntimeError(
            "For video with OpenAI, install: pip install imageio imageio-ffmpeg"
        ) from None
    try:
        reader = imageio.get_reader(str(path), format="FFMPEG")
        frame = reader.get_data(0)
        reader.close()
    except Exception as e:
        raise RuntimeError(f"Could not read first frame from video {path}: {e}") from e
    buf = BytesIO()
    try:
        from PIL import Image
        Image.fromarray(frame).save(buf, format="JPEG")
    except ImportError:
        import imageio
        imageio.imwrite(buf, frame, format="JPEG")
    b64 = base64.standard_b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


@dataclass
class OpenAIDescriptionModel:
    """Generates visual descriptions using OpenAI gpt-4o-mini (vision). Use when Gemini quota is exhausted."""

    config: AppConfig

    def __post_init__(self) -> None:
        from openai import OpenAI
        self._client = OpenAI(api_key=self.config.openai_api_key)

    def describe(self, media_paths: List[Path], prompt: str) -> ContentDescription:
        """Build content with prompt + images (or first frame of videos), call OpenAI, return description."""
        content: List[dict] = [{"type": "text", "text": prompt}]
        for p in media_paths:
            if _path_is_video(p):
                logger.info("OpenAI: extracting first frame from video %s", p.name)
                content.append({
                    "type": "image_url",
                    "image_url": {"url": _video_first_frame_to_base64_data_url(p)},
                })
            else:
                logger.info("OpenAI: sending image %s", p.name)
                content.append({
                    "type": "image_url",
                    "image_url": {"url": _image_to_base64_data_url(p)},
                })
        logger.info("Calling OpenAI model gpt-4o-mini")
        response = self._client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": content}],
            max_tokens=1024,
        )
        text = (response.choices[0].message.content or "").strip()
        return ContentDescription(description=text)


# --- Hugging Face Inference API (free tier, no credit card; ~300 req/hour) ---

# Try in order; 410 Gone = model deprecated on serverless, try next
HF_IMAGE_CAPTION_MODELS = [
    "nlpconnect/vit-gpt2-image-captioning",
    "Salesforce/blip2-opt-2.7b",
    "microsoft/git-large-coco",
]


def _image_or_video_frame_to_bytes(path: Path) -> bytes:
    """Return image bytes, or first frame of video as JPEG bytes."""
    if _path_is_video(path):
        try:
            import imageio
        except ImportError:
            raise RuntimeError("For video with Hugging Face, install: pip install imageio imageio-ffmpeg") from None
        reader = imageio.get_reader(str(path), format="FFMPEG")
        frame = reader.get_data(0)
        reader.close()
        buf = BytesIO()
        try:
            from PIL import Image
            Image.fromarray(frame).save(buf, format="JPEG")
        except ImportError:
            import imageio
            imageio.imwrite(buf, frame, format="JPEG")
        return buf.getvalue()
    return path.read_bytes()


@dataclass
class HuggingFaceDescriptionModel:
    """Uses Hugging Face Inference API (free tier, no card). Image captioning only; good for testing."""

    config: AppConfig

    def _caption_image(self, img_bytes: bytes, token: str, model_id: str) -> tuple[str | None, bool]:
        """Call one HF model; return (caption, use_this_model_ok). If 410/404, return (None, False) to try next model."""
        import urllib.request
        import urllib.error
        req = urllib.request.Request(
            f"https://api-inference.huggingface.co/models/{model_id}",
            data=img_bytes,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/octet-stream",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                out = resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code in (410, 404):
                return None, False
            logger.warning("HF API HTTP %s for %s: %s", e.code, model_id, e)
            return None, True
        except Exception as e:
            logger.warning("HF API error for %s: %s", model_id, e)
            return None, True
        try:
            data = json.loads(out)
            if isinstance(data, list) and len(data) > 0 and "generated_text" in data[0]:
                return data[0]["generated_text"].strip(), True
            if isinstance(data, dict) and "generated_text" in data:
                return data["generated_text"].strip(), True
            if isinstance(data, list) and len(data) > 0:
                return (data[0].get("generated_text") or str(data[0]))[:500], True
            return out[:300] if out else None, True
        except json.JSONDecodeError:
            return (out[:300] if out else None), True

    def describe(self, media_paths: List[Path], prompt: str) -> ContentDescription:
        """Call HF image-captioning per image/frame, then combine with prompt context."""
        import urllib.request
        captions: List[str] = []
        token = self.config.huggingface_token
        model_ids = list(HF_IMAGE_CAPTION_MODELS)
        for i, p in enumerate(media_paths):
            logger.info("Hugging Face: captioning %s (%d/%d)", p.name, i + 1, len(media_paths))
            try:
                img_bytes = _image_or_video_frame_to_bytes(p)
            except Exception as e:
                logger.warning("Skipping %s: %s", p.name, e)
                captions.append(f"[{p.name}: could not load]")
                continue
            caption = None
            for mid in model_ids:
                caption, keep = self._caption_image(img_bytes, token, mid)
                if caption:
                    break
                if not keep:
                    logger.info("Model %s unavailable (410/404), trying next.", mid)
                    continue
            if caption:
                captions.append(caption)
            else:
                captions.append(f"[{p.name}: no caption from HF]")
        combined = "\n\n".join(f"• {c}" for c in captions) if captions else "(No captions generated.)"
        if prompt.strip():
            combined = f"Context: {prompt.strip()}\n\nDescriptions:\n{combined}"
        return ContentDescription(description=combined)
