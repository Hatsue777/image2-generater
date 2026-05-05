"""Generic OpenAI-compatible provider implementation.

Supports any provider that follows the OpenAI /v1/images/generations API format,
such as Silicon Flow, Zhipu AI, Tongyi Wanxiang, etc.
"""

import time
from typing import Optional

import httpx

from image_gen.core.base import BaseImageProvider
from image_gen.core.models import (
    GeneratedImage,
    ImageGenerationRequest,
    ImageGenerationResponse,
    ProviderConfig,
)
from image_gen.core.exceptions import (
    AuthenticationError,
    ProviderError,
    RateLimitError,
    ValidationError,
)


class GenericOpenAICompatibleProvider(BaseImageProvider):
    """Generic provider for OpenAI-compatible APIs."""

    name = "generic_openai"
    supported_operations = ["generate", "edit"]

    # Commonly supported sizes by compatible providers
    COMMON_SIZES = [
        "1024x1024", "1024x1792", "1792x1024",
        "512x512", "768x768", "1024x768", "768x1024",
    ]

    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        if not config.base_url:
            raise ValidationError(
                "Generic OpenAI-compatible provider requires a custom base_url"
            )
        self.base_url = config.base_url.rstrip("/")
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {config.api_key}",
                "Content-Type": "application/json",
            },
            timeout=config.timeout,
        )

    def _validate_request(self, request: ImageGenerationRequest) -> None:
        """Validate request parameters."""
        if request.size not in self.COMMON_SIZES:
            pass

    async def generate(self, request: ImageGenerationRequest) -> ImageGenerationResponse:
        """Generate images using generic OpenAI-compatible API."""
        self._validate_request(request)

        model = request.model or "default"

        payload = {
            "model": model,
            "prompt": request.prompt,
            "n": request.n,
            "size": request.size,
            "response_format": request.response_format if request.response_format != "bytes" else "b64_json",
        }

        if request.quality:
            payload["quality"] = request.quality

        if request.style:
            payload["style"] = request.style

        if request.extra_params:
            payload.update(request.extra_params)

        try:
            response = await self.client.post("/images/generations", json=payload)

            if response.status_code == 429:
                raise RateLimitError(
                    "Rate limit exceeded. Please try again later.",
                    provider_name=self.name,
                    status_code=429,
                )
            elif response.status_code == 401:
                raise AuthenticationError(
                    "Invalid API key.",
                    provider_name=self.name,
                    status_code=401,
                )

            response.raise_for_status()
            result = response.json()

            return self._parse_response(result, model)

        except httpx.HTTPStatusError as e:
            raise ProviderError(
                f"API error: {e.response.text}",
                provider_name=self.name,
                status_code=e.response.status_code,
            )
        except httpx.RequestError as e:
            raise ProviderError(
                f"Network error: {str(e)}",
                provider_name=self.name,
            )

    async def edit(
        self,
        request: ImageGenerationRequest,
        image_data: bytes,
        mask_data: Optional[bytes] = None,
    ) -> ImageGenerationResponse:
        """Edit an image using generic OpenAI-compatible API."""
        self._validate_request(request)

        model = request.model or "default"

        mime_type = "image/png"
        ext = "png"
        if image_data[:3] == b"\xff\xd8\xff":
            mime_type = "image/jpeg"
            ext = "jpg"
        elif image_data[:4] == b"RIFF" and image_data[8:12] == b"WEBP":
            mime_type = "image/webp"
            ext = "webp"

        files = [
            ("image", (f"image.{ext}", image_data, mime_type)),
            ("prompt", (None, request.prompt)),
            ("model", (None, model)),
            ("n", (None, str(request.n))),
            ("size", (None, request.size)),
        ]

        if request.quality:
            files.append(("quality", (None, request.quality)))

        response_format = request.response_format if request.response_format != "bytes" else "b64_json"
        files.append(("response_format", (None, response_format)))

        if mask_data:
            files.append(("mask", ("mask.png", mask_data, "image/png")))

        if request.extra_params:
            for key, value in request.extra_params.items():
                if value is not None:
                    files.append((key, (None, str(value))))

        try:
            response = await self.client.post("/images/edits", files=files)

            if response.status_code == 429:
                raise RateLimitError(
                    "Rate limit exceeded. Please try again later.",
                    provider_name=self.name,
                    status_code=429,
                )
            elif response.status_code == 401:
                raise AuthenticationError(
                    "Invalid API key.",
                    provider_name=self.name,
                    status_code=401,
                )

            response.raise_for_status()
            result = response.json()
            return self._parse_response(result, model)

        except httpx.HTTPStatusError as e:
            raise ProviderError(
                f"API error: {e.response.text}",
                provider_name=self.name,
                status_code=e.response.status_code,
            )
        except httpx.RequestError as e:
            raise ProviderError(
                f"Network error: {str(e)}",
                provider_name=self.name,
            )

    def _parse_response(self, result: dict, model: str) -> ImageGenerationResponse:
        """Parse generic OpenAI-compatible response into unified format."""
        images = []

        for item in result.get("data", []):
            img = GeneratedImage()

            if "url" in item:
                img.url = item["url"]
            elif "b64_json" in item:
                img.b64_json = item["b64_json"]

            if "revised_prompt" in item:
                img.revised_prompt = item["revised_prompt"]

            images.append(img)

        return ImageGenerationResponse(
            created=result.get("created", int(time.time())),
            data=images,
            provider=self.name,
            model=model,
            raw_response=result,
        )

    async def close(self):
        """Close HTTP client."""
        await self.client.aclose()
