"""Stability AI provider implementation."""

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


class StabilityProvider(BaseImageProvider):
    """Stability AI SD3 / Stable Image provider."""
    
    name = "stability"
    supported_operations = ["generate", "edit", "upscale"]
    
    # Aspect ratio to size mapping (approximate)
    ASPECT_RATIO_MAP = {
        "1024x1024": "1:1",
        "1024x576": "16:9",
        "576x1024": "9:16",
        "1024x768": "4:3",
        "768x1024": "3:4",
        "1024x490": "21:9",
        "490x1024": "9:21",
        "1024x640": "16:10",
        "640x1024": "10:16",
    }
    
    # Supported aspect ratios by Stability API
    SUPPORTED_ASPECT_RATIOS = [
        "16:9", "1:1", "21:9", "2:3", "3:2", "4:5", "5:4", "9:16", "9:21"
    ]
    
    # Default model
    DEFAULT_MODEL = "sd3.5-large"
    
    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        self.base_url = config.base_url or "https://api.stability.ai/v2beta"
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {config.api_key}",
                "Content-Type": "application/json",
            },
            timeout=config.timeout,
        )
    
    def _size_to_aspect_ratio(self, size: str) -> str:
        """Convert WIDTHxHEIGHT to aspect ratio."""
        if size in self.ASPECT_RATIO_MAP:
            return self.ASPECT_RATIO_MAP[size]
        
        # Calculate closest aspect ratio
        width, height = map(int, size.split("x"))
        ratio = width / height
        
        if abs(ratio - 1.0) < 0.1:
            return "1:1"
        elif abs(ratio - 16/9) < 0.2:
            return "16:9"
        elif abs(ratio - 9/16) < 0.2:
            return "9:16"
        elif abs(ratio - 4/3) < 0.15:
            return "4:3"
        elif abs(ratio - 3/4) < 0.15:
            return "3:4"
        else:
            return "1:1"  # Default fallback
    
    def _validate_request(self, request: ImageGenerationRequest) -> None:
        """Validate request parameters for Stability AI."""
        aspect_ratio = self._size_to_aspect_ratio(request.size)
        
        if aspect_ratio not in self.SUPPORTED_ASPECT_RATIOS:
            raise ValidationError(
                f"Aspect ratio '{aspect_ratio}' not supported. "
                f"Supported: {', '.join(self.SUPPORTED_ASPECT_RATIOS)}"
            )
    
    async def generate(self, request: ImageGenerationRequest) -> ImageGenerationResponse:
        """Generate images using Stability AI API."""
        self._validate_request(request)
        
        model = request.model or self.DEFAULT_MODEL
        aspect_ratio = self._size_to_aspect_ratio(request.size)
        
        # Map quality to output format preference
        output_format = "png"
        if request.quality in ["low", "medium"]:
            output_format = "jpeg"
        
        payload = {
            "prompt": request.prompt,
            "aspect_ratio": aspect_ratio,
            "model": model,
            "output_format": output_format,
            "seed": request.seed if request.seed is not None else 0,
        }
        
        # Add negative prompt if provided
        if request.negative_prompt:
            payload["negative_prompt"] = request.negative_prompt
        
        # Add style preset if provided
        if request.style:
            payload["style_preset"] = request.style
        
        # Merge extra params
        if request.extra_params:
            payload.update(request.extra_params)
        
        # Determine endpoint based on model/tier
        endpoint = "/stable-image/generate/sd3"
        if "core" in model:
            endpoint = "/stable-image/generate/core"
        elif "ultra" in model:
            endpoint = "/stable-image/generate/ultra"
        
        try:
            response = await self.client.post(endpoint, json=payload)
            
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
            
            return self._parse_response(result, model, request)
            
        except httpx.HTTPStatusError as e:
            raise ProviderError(
                f"Stability AI API error: {e.response.text}",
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
        """Edit an image using Stability AI inpainting."""
        if not mask_data:
            raise ValidationError("Mask data is required for Stability AI inpainting")
        
        files = {
            "image": ("image.png", image_data, "image/png"),
            "mask": ("mask.png", mask_data, "image/png"),
        }
        
        data = {
            "prompt": request.prompt,
            "seed": str(request.seed) if request.seed else "0",
        }
        
        try:
            response = await self.client.post(
                "/stable-image/edit/inpaint",
                files=files,
                data=data,
            )
            response.raise_for_status()
            result = response.json()
            return self._parse_response(result, request.model or self.DEFAULT_MODEL, request)
            
        except httpx.HTTPStatusError as e:
            raise ProviderError(
                f"Stability AI API error: {e.response.text}",
                provider_name=self.name,
                status_code=e.response.status_code,
            )
    
    async def upscale(self, image_data: bytes, scale: int = 2) -> ImageGenerationResponse:
        """Upscale an image using Stability AI."""
        files = {
            "image": ("image.png", image_data, "image/png"),
        }
        
        data = {
            "prompt": "",  # Optional for upscale
        }
        
        try:
            response = await self.client.post(
                "/stable-image/edit/upscale",
                files=files,
                data=data,
            )
            response.raise_for_status()
            result = response.json()
            
            return ImageGenerationResponse(
                created=int(time.time()),
                data=[self._parse_image_data(result)],
                provider=self.name,
                model="upscale",
                raw_response=result,
            )
            
        except httpx.HTTPStatusError as e:
            raise ProviderError(
                f"Stability AI API error: {e.response.text}",
                provider_name=self.name,
                status_code=e.response.status_code,
            )
    
    def _parse_response(
        self, 
        result: dict, 
        model: str, 
        request: ImageGenerationRequest
    ) -> ImageGenerationResponse:
        """Parse Stability AI API response into unified format."""
        images = [self._parse_image_data(result)]
        
        return ImageGenerationResponse(
            created=int(time.time()),
            data=images,
            provider=self.name,
            model=model,
            raw_response=result,
        )
    
    def _parse_image_data(self, result: dict) -> GeneratedImage:
        """Parse single image data from Stability response."""
        img = GeneratedImage()
        
        if "image" in result:
            # Stability returns base64 in "image" field
            img.b64_json = result["image"]
            if not img.b64_json.startswith("data:"):
                img.b64_json = img.b64_json  # Already raw base64
        
        if "seed" in result:
            img.seed = result["seed"]
        
        if "finish_reason" in result:
            # Check for errors
            if result["finish_reason"] != "SUCCESS":
                raise ProviderError(
                    f"Generation failed: {result.get('finish_reason')}",
                    provider_name=self.name,
                )
        
        return img
    
    async def close(self):
        """Close HTTP client."""
        await self.client.aclose()
