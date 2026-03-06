from __future__ import annotations

from .utils import ContentRow


class PromptBuilder:
    """Builds description-focused prompts that adapt based on content format."""

    def build_prompt(
        self, row: ContentRow, file_count: int, has_video: bool
    ) -> str:
        """
        Build a prompt that asks Gemini to describe the visual content.

        - Video / Reel: describe scenes, actions, mood, visuals in the video.
        - Carousel (multiple images): describe each slide individually.
        - Single image / Post: describe the image in detail.
        """
        title_ctx = f'Title: "{row.title}"' if row.title else ""
        format_ctx = f"Format: {row.format}" if row.format else ""
        ref_ctx = f"Reference: {row.reference}" if row.reference else ""
        desc_ctx = f"Existing description: {row.description}" if row.description else ""

        metadata = "\n".join(
            line for line in [title_ctx, format_ctx, ref_ctx, desc_ctx] if line
        )

        fmt = (row.format or "").strip().upper()
        is_video = has_video or fmt == "REEL"
        is_carousel = file_count > 1 or fmt == "CAROUSEL"

        if is_video:
            return self._video_prompt(metadata)
        if is_carousel:
            return self._carousel_prompt(metadata, file_count)
        return self._image_prompt(metadata)

    def _video_prompt(self, metadata: str) -> str:
        return f"""
You are a visual content analyst. You are given a video file.

{metadata}

Describe what happens in this video in rich detail:
- What scenes are shown? What spaces, objects, or people appear?
- What actions or transitions take place?
- What is the mood, color palette, and lighting like?
- What is the overall visual narrative?

Write a clear, detailed description in plain text (no JSON, no markdown headers).
Keep it concise but thorough — aim for 4–10 sentences.
""".strip()

    def _carousel_prompt(self, metadata: str, file_count: int) -> str:
        slide_instructions = "\n".join(
            f"- Slide {i}: describe what is shown in this image."
            for i in range(1, file_count + 1)
        )
        return f"""
You are a visual content analyst. You are given {file_count} images that form a carousel post.

{metadata}

Describe each image individually using this format:

{slide_instructions}

For each slide, mention:
- What is shown (subjects, spaces, objects, textures, materials).
- Colors, lighting, and composition.
- The mood or feeling the image conveys.

Write in plain text. Keep each slide description to 2–4 sentences.
""".strip()

    def _image_prompt(self, metadata: str) -> str:
        return f"""
You are a visual content analyst. You are given a single image.

{metadata}

Describe this image in rich detail:
- What is shown? (subjects, spaces, objects, textures, materials)
- What are the dominant colors, lighting, and composition?
- What mood or feeling does the image convey?

Write a clear, detailed description in plain text (no JSON, no markdown headers).
Keep it concise but thorough — aim for 3–6 sentences.
""".strip()
