"""OpenAI DALL-E / GPT-Image-1 provider implementation."""

import base64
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
    UnsupportedOperationError,
    ValidationError,
)


class OpenAIProvider(BaseImageProvider):
    """OpenAI DALL-E 3 / GPT-Image-1 / GPT-Image-2 provider."""
    
    name = "openai"
    supported_operations = ["generate", "edit", "variation"]
    
    # OpenAI supported sizes by model
    SUPPORTED_SIZES = {
        "dall-e-3": ["1024x1024", "1024x1792", "1792x1024"],
        "dall-e-2": ["256x256", "512x512", "1024x1024"],
        "gpt-image-1": ["1024x1024", "1024x1536", "1536x1024"],
        "gpt-image-2": [
            "auto", "1024x1024", "1536x1024", "1024x1536",
            "2048x2048", "2048x1152", "3840x2160", "2160x3840",
        ],
    }
    
    # Default model
    DEFAULT_MODEL = "dall-e-3"
    
    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        self.base_url = config.base_url or "https://api.openai.com/v1"
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {config.api_key}",
                "Content-Type": "application/json",
            },
            timeout=config.timeout,
        )
    
    def _validate_config(self) -> None:
        super()._validate_config()
        if not self.config.api_key.startswith(("sk-", "sk-proj-")):
            # Allow but warn - some compatible APIs use different prefixes
            pass
    
    def _get_model(self, request: ImageGenerationRequest) -> str:
        """Determine the model to use."""
        if request.model:
            return request.model
        return self.DEFAULT_MODEL
    
    def _validate_request(self, request: ImageGenerationRequest) -> None:
        """Validate request parameters for OpenAI."""
        model = self._get_model(request)
        
        if model not in self.SUPPORTED_SIZES:
            raise ValidationError(
                f"Unsupported model: {model}. "
                f"Supported: {', '.join(self.SUPPORTED_SIZES.keys())}"
            )
        
        if request.size not in self.SUPPORTED_SIZES[model]:
            raise ValidationError(
                f"Size '{request.size}' not supported for {model}. "
                f"Supported: {', '.join(self.SUPPORTED_SIZES[model])}"
            )
        
        # DALL-E 3 only supports n=1
        if model == "dall-e-3" and request.n != 1:
            raise ValidationError("DALL-E 3 only supports n=1")
        
        # DALL-E 2 supports 1-10
        if model == "dall-e-2" and request.n > 10:
            raise ValidationError("DALL-E 2 supports maximum n=10")
        
        # Validate quality for supported models
        if model in ["dall-e-3", "gpt-image-1"] and request.quality not in ["standard", "high"]:
            raise ValidationError(
                f"Quality must be 'standard' or 'high' for {model}"
            )
        
        # GPT-Image-2 supports auto/high/medium/low
        if model == "gpt-image-2" and request.quality not in ["auto", "standard", "high", "medium", "low"]:
            raise ValidationError(
                f"Quality must be 'auto', 'high', 'medium', or 'low' for {model}"
            )
    
    async def generate(self, request: ImageGenerationRequest) -> ImageGenerationResponse:
        """Generate images using OpenAI API."""
        self._validate_request(request)
        
        model = self._get_model(request)
        
        payload = {
            "model": model,
            "prompt": request.prompt,
            "n": request.n,
            "size": request.size,
            "response_format": request.response_format if request.response_format != "bytes" else "b64_json",
        }
        
        # Add optional parameters
        if request.quality and model in ["dall-e-3", "gpt-image-1", "gpt-image-2"]:
            payload["quality"] = request.quality
        
        if request.style and model == "dall-e-3":
            payload["style"] = request.style
        
        # Merge extra params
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
                f"OpenAI API error: {e.response.text}",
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
        """Edit an image using OpenAI API."""
        model = self._get_model(request)
        
        if model == "dall-e-3":
            raise UnsupportedOperationError("DALL-E 3 does not support image editing. Use DALL-E 2 or GPT-Image-1.")
        
        # Build multipart form data
        files = {
            "image": ("image.png", image_data, "image/png"),
            "prompt": (None, request.prompt),
            "n": (None, str(request.n)),
            "size": (None, request.size),
        }
        
        if mask_data:
            files["mask"] = ("mask.png", mask_data, "image/png")
        
        try:
            response = await self.client.post(
                "/images/edits",
                files=files,
            )
            response.raise_for_status()
            result = response.json()
            return self._parse_response(result, model)
            
        except httpx.HTTPStatusError as e:
            raise ProviderError(
                f"OpenAI API error: {e.response.text}",
                provider_name=self.name,
                status_code=e.response.status_code,
            )
    
    async def variation(
        self,
        request: ImageGenerationRequest,
        image_data: bytes,
    ) -> ImageGenerationResponse:
        """Generate variations of an image."""
        model = self._get_model(request)
        
        if model == "dall-e-3":
            raise UnsupportedOperationError("DALL-E 3 does not support variations. Use DALL-E 2.")
        
        files = {
            "image": ("image.png", image_data, "image/png"),
            "n": (None, str(request.n)),
            "size": (None, request.size),
        }
        
        try:
            response = await self.client.post("/images/variations", files=files)
            response.raise_for_status()
            result = response.json()
            return self._parse_response(result, model)
            
        except httpx.HTTPStatusError as e:
            raise ProviderError(
                f"OpenAI API error: {e.response.text}",
                provider_name=self.name,
                status_code=e.response.status_code,
            )
    
    def _parse_response(self, result: dict, model: str) -> ImageGenerationResponse:
        """Parse OpenAI API response into unified format."""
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
