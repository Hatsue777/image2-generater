"""Pydantic models for request/response data validation."""

from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator


class ProviderConfig(BaseModel):
    """Provider connection configuration."""
    
    api_key: str = Field(..., description="API密钥")
    base_url: Optional[str] = Field(None, description="自定义API基础URL")
    timeout: int = Field(60, ge=5, le=300, description="请求超时时间(秒)")
    max_retries: int = Field(3, ge=0, le=10, description="最大重试次数")


class ImageGenerationRequest(BaseModel):
    """Unified image generation request model."""
    
    prompt: str = Field(..., min_length=1, max_length=32000, description="图像描述提示词")
    negative_prompt: Optional[str] = Field(None, max_length=10000, description="反向提示词")
    n: int = Field(1, ge=1, le=10, description="生成数量")
    size: str = Field("1024x1024", description="图像尺寸，格式: WIDTHxHEIGHT")
    quality: Literal["standard", "high", "medium", "low", "auto"] = Field("standard", description="图像质量")
    style: Optional[str] = Field(None, description="风格预设")
    response_format: Literal["url", "b64_json", "bytes"] = Field("url", description="响应格式")
    seed: Optional[int] = Field(None, ge=0, le=4294967295, description="随机种子")
    model: Optional[str] = Field(None, description="指定模型名称")
    
    # Provider-specific extensions
    extra_params: Optional[dict] = Field(default_factory=dict, description="Provider额外参数")
    
    @field_validator("size")
    @classmethod
    def validate_size(cls, v: str) -> str:
        """Validate size format."""
        # Allow special values like "auto"
        if v == "auto":
            return v
        if "x" not in v:
            raise ValueError("Size must be in format 'WIDTHxHEIGHT' (e.g., '1024x1024') or 'auto'")
        parts = v.split("x")
        if len(parts) != 2:
            raise ValueError("Size must contain exactly one 'x' separator")
        try:
            w, h = int(parts[0]), int(parts[1])
            if w <= 0 or h <= 0:
                raise ValueError
        except ValueError:
            raise ValueError("Width and height must be positive integers")
        return v
    
    def get_width_height(self) -> tuple[int, int]:
        """Parse size into width and height integers."""
        parts = self.size.split("x")
        return int(parts[0]), int(parts[1])


class GeneratedImage(BaseModel):
    """Single generated image result."""
    
    url: Optional[str] = Field(None, description="图片URL")
    b64_json: Optional[str] = Field(None, description="Base64编码的图片数据")
    bytes_data: Optional[bytes] = Field(None, description="二进制图片数据")
    revised_prompt: Optional[str] = Field(None, description="优化后的提示词")
    seed: Optional[int] = Field(None, description="使用的随机种子")
    mime_type: str = Field("image/png", description="图片MIME类型")


class ImageGenerationResponse(BaseModel):
    """Unified image generation response model."""
    
    created: int = Field(..., description="创建时间戳(Unix)")
    data: list[GeneratedImage] = Field(..., description="生成的图片列表")
    provider: str = Field(..., description="使用的Provider名称")
    model: Optional[str] = Field(None, description="实际使用的模型")
    raw_response: Optional[dict] = Field(None, description="原始API响应(调试用)")
