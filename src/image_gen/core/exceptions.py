"""Custom exceptions for the image generation SDK."""


class ImageGenError(Exception):
    """Base exception for all image generation errors."""
    pass


class ProviderError(ImageGenError):
    """Raised when a provider API returns an error or is unreachable."""
    
    def __init__(self, message: str, provider_name: str = None, status_code: int = None):
        super().__init__(message)
        self.provider_name = provider_name
        self.status_code = status_code


class ValidationError(ImageGenError):
    """Raised when request parameters fail validation."""
    pass


class UnsupportedOperationError(ImageGenError):
    """Raised when a provider does not support a requested operation."""
    pass


class RateLimitError(ProviderError):
    """Raised when API rate limit is exceeded."""
    pass


class AuthenticationError(ProviderError):
    """Raised when API key is invalid or missing."""
    pass
