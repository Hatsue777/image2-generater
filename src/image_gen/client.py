"""Unified image generation client with factory pattern."""

from typing import Optional, Union

from image_gen.core.base import BaseImageProvider
from image_gen.core.models import ImageGenerationRequest, ImageGenerationResponse, ProviderConfig
from image_gen.core.exceptions import ImageGenError, ValidationError
from image_gen.providers.openai_provider import OpenAIProvider
from image_gen.providers.stability_provider import StabilityProvider
from image_gen.providers.generic_provider import GenericOpenAICompatibleProvider
from image_gen.providers.dmxapi_provider import DMXAPIProvider


class ImageGenClient:
    """Unified client for multi-provider image generation.
    
    Usage:
        ```python
        client = ImageGenClient()
        
        # Register providers
        client.register_openai(api_key="sk-...")
        client.register_stability(api_key="sk-...")
        
        # Generate with specific provider
        response = await client.generate(
            provider="openai",
            prompt="A serene Japanese garden",
            size="1024x1024",
        )
        
        # Auto-fallback
        response = await client.generate_with_fallback(
            prompt="A serene Japanese garden",
            providers=["openai", "stability"],
        )
        ```
    """
    
    def __init__(self):
        self._providers: dict[str, BaseImageProvider] = {}
    
    def register(
        self, 
        name: str, 
        provider: BaseImageProvider
    ) -> "ImageGenClient":
        """Register a custom provider instance."""
        self._providers[name] = provider
        return self
    
    def register_openai(
        self,
        api_key: str,
        base_url: Optional[str] = None,
        timeout: int = 60,
        max_retries: int = 3,
    ) -> "ImageGenClient":
        """Register OpenAI provider."""
        config = ProviderConfig(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
        )
        self._providers["openai"] = OpenAIProvider(config)
        return self
    
    def register_stability(
        self,
        api_key: str,
        base_url: Optional[str] = None,
        timeout: int = 60,
        max_retries: int = 3,
    ) -> "ImageGenClient":
        """Register Stability AI provider."""
        config = ProviderConfig(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
        )
        self._providers["stability"] = StabilityProvider(config)
        return self
    
    def register_generic(
        self,
        name: str,
        api_key: str,
        base_url: str,
        timeout: int = 60,
        max_retries: int = 3,
    ) -> "ImageGenClient":
        """Register a generic OpenAI-compatible provider.
        
        Args:
            name: Provider identifier (e.g., "siliconflow", "zhipu")
            api_key: API key
            base_url: Provider base URL (e.g., "https://api.siliconflow.cn/v1")
        """
        config = ProviderConfig(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
        )
        provider = GenericOpenAICompatibleProvider(config)
        provider.name = name  # Override default name
        self._providers[name] = provider
        return self
    
    def register_dmxapi(
        self,
        api_key: str,
        base_url: Optional[str] = None,
        timeout: int = 120,
        max_retries: int = 3,
    ) -> "ImageGenClient":
        """Register DMXAPI (dmxapi.cn) provider.
        
        Args:
            api_key: DMXAPI API key
            base_url: Custom base URL (default: https://www.dmxapi.cn/v1)
            timeout: Request timeout in seconds (default: 120, image gen can be slow)
        """
        config = ProviderConfig(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
        )
        self._providers["dmxapi"] = DMXAPIProvider(config)
        return self
    
    def get_provider(self, name: str) -> BaseImageProvider:
        """Get a registered provider by name."""
        if name not in self._providers:
            raise ValidationError(
                f"Provider '{name}' not registered. "
                f"Available: {', '.join(self._providers.keys())}"
            )
        return self._providers[name]
    
    def list_providers(self) -> list[str]:
        """List all registered provider names."""
        return list(self._providers.keys())
    
    async def generate(
        self,
        provider: str,
        prompt: str,
        n: int = 1,
        size: str = "1024x1024",
        quality: str = "standard",
        style: Optional[str] = None,
        response_format: str = "url",
        seed: Optional[int] = None,
        model: Optional[str] = None,
        negative_prompt: Optional[str] = None,
        extra_params: Optional[dict] = None,
    ) -> ImageGenerationResponse:
        """Generate images using specified provider.
        
        Args:
            provider: Provider name (e.g., "openai", "stability")
            prompt: Image description
            n: Number of images to generate
            size: Image size (e.g., "1024x1024")
            quality: Image quality (standard/high/medium/low)
            style: Style preset
            response_format: Response format (url/b64_json/bytes)
            seed: Random seed for reproducibility
            model: Specific model name
            negative_prompt: Negative prompt (if supported)
            extra_params: Provider-specific extra parameters
        
        Returns:
            ImageGenerationResponse with generated images
        """
        prov = self.get_provider(provider)
        
        request = ImageGenerationRequest(
            prompt=prompt,
            n=n,
            size=size,
            quality=quality,
            style=style,
            response_format=response_format,
            seed=seed,
            model=model,
            negative_prompt=negative_prompt,
            extra_params=extra_params or {},
        )
        
        return await prov.generate(request)
    
    async def generate_with_fallback(
        self,
        prompt: str,
        providers: list[str],
        n: int = 1,
        size: str = "1024x1024",
        quality: str = "standard",
        style: Optional[str] = None,
        response_format: str = "url",
        seed: Optional[int] = None,
        model: Optional[str] = None,
        negative_prompt: Optional[str] = None,
        extra_params: Optional[dict] = None,
    ) -> ImageGenerationResponse:
        """Generate images with automatic fallback across providers.
        
        Tries each provider in order until one succeeds.
        """
        last_error = None
        
        for provider_name in providers:
            try:
                return await self.generate(
                    provider=provider_name,
                    prompt=prompt,
                    n=n,
                    size=size,
                    quality=quality,
                    style=style,
                    response_format=response_format,
                    seed=seed,
                    model=model,
                    negative_prompt=negative_prompt,
                    extra_params=extra_params,
                )
            except ImageGenError as e:
                last_error = e
                continue
        
        raise ProviderError(
            f"All providers failed. Last error: {last_error}",
            provider_name=",".join(providers),
        )
    
    async def edit(
        self,
        provider: str,
        prompt: str,
        image_data: bytes,
        mask_data: Optional[bytes] = None,
        **kwargs,
    ) -> ImageGenerationResponse:
        """Edit an image using specified provider."""
        prov = self.get_provider(provider)
        
        if not prov.supports("edit"):
            raise ValidationError(f"Provider '{provider}' does not support image editing")
        
        request = ImageGenerationRequest(prompt=prompt, **kwargs)
        return await prov.edit(request, image_data, mask_data)
    
    async def upscale(
        self,
        provider: str,
        image_data: bytes,
        scale: int = 2,
    ) -> ImageGenerationResponse:
        """Upscale an image using specified provider."""
        prov = self.get_provider(provider)
        
        if not prov.supports("upscale"):
            raise ValidationError(f"Provider '{provider}' does not support upscaling")
        
        return await prov.upscale(image_data, scale)
    
    async def close(self):
        """Close all provider connections."""
        for provider in self._providers.values():
            if hasattr(provider, "close"):
                await provider.close()
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()
