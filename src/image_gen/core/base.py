"""Abstract base class for all image providers."""

from abc import ABC, abstractmethod
from typing import Optional

from .models import ImageGenerationRequest, ImageGenerationResponse, ProviderConfig


class BaseImageProvider(ABC):
    """Abstract base class for image generation providers."""
    
    name: str = "base"
    supported_operations: list[str] = ["generate"]
    
    def __init__(self, config: ProviderConfig):
        self.config = config
        self._validate_config()
    
    def _validate_config(self) -> None:
        """Validate provider configuration. Override if needed."""
        if not self.config.api_key:
            raise ValueError(f"{self.name} provider requires an API key")
    
    @abstractmethod
    async def generate(self, request: ImageGenerationRequest) -> ImageGenerationResponse:
        """Generate images from text prompt."""
        pass
    
    async def edit(
        self, 
        request: ImageGenerationRequest, 
        image_data: bytes,
        mask_data: Optional[bytes] = None
    ) -> ImageGenerationResponse:
        """Edit an existing image (inpainting). Override if supported."""
        raise NotImplementedError(f"{self.name} does not support image editing")
    
    async def upscale(self, image_data: bytes, scale: int = 2) -> ImageGenerationResponse:
        """Upscale an image. Override if supported."""
        raise NotImplementedError(f"{self.name} does not support upscaling")
    
    async def variation(
        self, 
        request: ImageGenerationRequest, 
        image_data: bytes
    ) -> ImageGenerationResponse:
        """Generate variations of an image. Override if supported."""
        raise NotImplementedError(f"{self.name} does not support variations")
    
    def supports(self, operation: str) -> bool:
        """Check if provider supports a given operation."""
        return operation in self.supported_operations
    
    @property
    def is_async(self) -> bool:
        """Whether this provider uses async job polling."""
        return False
