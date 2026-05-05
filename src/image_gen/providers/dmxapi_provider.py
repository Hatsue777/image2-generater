"""DMXAPI (dmxapi.cn) provider implementation.

Supports gpt-image-2 with extended parameters:
- output_format: png / jpeg / webp
- output_compression: 0-100 (jpeg/webp only)
- moderation: auto / low
"""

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
    ValidationError,
)


class DMXAPIProvider(BaseImageProvider):
    """DMXAPI (dmxapi.cn) GPT-Image-2 provider."""
    
    name = "dmxapi"
    supported_operations = ["generate", "edit"]
    
    # Supported sizes
    SUPPORTED_SIZES = {
        "gpt-image-2": [
            "auto", "1024x1024", "1536x1024", "1024x1536",
            "2048x2048", "2048x1152", "3840x2160", "2160x3840",
        ],
        "gpt-image-2-all": [
            "auto", "1024x1024", "1536x1024", "1024x1536",
            "2048x2048", "2048x1152", "3840x2160", "2160x3840",
        ],
    }
    
    DEFAULT_MODEL = "gpt-image-2"
    DEFAULT_BASE_URL = "https://www.dmxapi.cn/v1"
    
    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        self.base_url = config.base_url or self.DEFAULT_BASE_URL
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {config.api_key}",
                # Do NOT set Content-Type here - httpx will set it automatically
                # (application/json for json=, multipart/form-data for files=)
            },
            timeout=config.timeout,
        )
    
    def _get_model(self, request: ImageGenerationRequest) -> str:
        """Determine the model to use."""
        return request.model or self.DEFAULT_MODEL
    
    def _validate_request(self, request: ImageGenerationRequest) -> None:
        """Validate request parameters for DMXAPI."""
        model = self._get_model(request)
        
        if model not in self.SUPPORTED_SIZES:
            raise ValidationError(
                f"Unsupported model: {model}. "
                f"Supported: {', '.join(self.SUPPORTED_SIZES.keys())}"
            )
        
        # Allow "auto", predefined sizes, or any WIDTHxHEIGHT format (custom sizes)
        if request.size == "auto":
            pass
        elif request.size in self.SUPPORTED_SIZES.get(model, []):
            pass
        else:
            # Validate custom size format
            try:
                parts = request.size.split("x")
                w, h = int(parts[0]), int(parts[1])
                if w < 256 or w > 4096 or h < 256 or h > 4096:
                    raise ValidationError(
                        f"Custom size dimensions must be between 256 and 4096. Got: {request.size}"
                    )
            except (ValueError, IndexError):
                raise ValidationError(
                    f"Invalid size format: '{request.size}'. Use 'WIDTHxHEIGHT' (e.g., '1200x800')"
                )
        
        if request.n < 1 or request.n > 10:
            raise ValidationError("n must be between 1 and 10")
    
    async def generate(self, request: ImageGenerationRequest) -> ImageGenerationResponse:
        """Generate images using DMXAPI with reference image support."""
        self._validate_request(request)

        model = self._get_model(request)

        payload = {
            "model": model,
            "prompt": request.prompt,
            "n": request.n,
            "size": request.size,
        }

        # Reference image handling for gpt-image-2-all
        if hasattr(request, 'reference_image') and request.reference_image:
            # According to Yunwu API docs, gpt-image-2-all uses 'image' param with URL array
            if model == "gpt-image-2-all":
                payload["image"] = [request.reference_image]
            else:
                # For standard gpt-image-2, we use the edit endpoint if reference is provided
                print(f"[DMXAPI] Reference image provided with model {model}, using edit endpoint instead")
                # Convert base64 or file to bytes for edit endpoint
                ref_image = request.reference_image

                # If reference_image is a file path (like /images/xxx.png)
                if isinstance(ref_image, str) and ref_image.startswith("/images/"):
                    ref_path = str(OUTPUT_DIR / ref_image.replace("/images/", ""))
                    with open(ref_path, "rb") as f:
                        image_data = f.read()
                    return await self.edit(
                        request=request,
                        image_data=image_data
                    )
                else:
                    raise ValueError("Reference image must be a valid file path for standard gpt-image-2")

        # Quality
        if request.quality:
            payload["quality"] = request.quality

        # Response format - DMXAPI defaults to b64_json
        resp_fmt = request.response_format
        if resp_fmt == "bytes":
            resp_fmt = "b64_json"
        payload["response_format"] = resp_fmt

        # DMXAPI-specific parameters from extra_params
        if request.extra_params:
            # output_format: png / jpeg / webp
            if "output_format" in request.extra_params:
                payload["output_format"] = request.extra_params["output_format"]

            # output_compression: 0-100 (jpeg/webp only)
            if "output_compression" in request.extra_params:
                payload["output_compression"] = request.extra_params["output_compression"]

            # moderation: auto / low
            if "moderation" in request.extra_params:
                payload["moderation"] = request.extra_params["moderation"]

            # Pass through any other extra params
            for key in request.extra_params:
                if key not in ("output_format", "output_compression", "moderation"):
                    payload[key] = request.extra_params[key]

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
            # Fallback to edit endpoint if gpt-image-2 with reference
            if "400" in str(e.response.status_code) and "image" in str(e.response.text.lower()):
                print(f"[DMXAPI] gpt-image-2 with reference image failed, trying edit endpoint")
                return await self._generate_via_edit(request)
            raise ProviderError(
                f"DMXAPI error: {e.response.text}",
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
        """Edit an image using DMXAPI.
        
        Try /images/edits with multipart first, fallback to /images/generations with image param.
        """
        model = self._get_model(request)
        
        # Detect image type
        mime_type = "image/png"
        ext = "png"
        if image_data[:3] == b"\xff\xd8\xff":
            mime_type = "image/jpeg"
            ext = "jpg"
        elif image_data[:4] == b"RIFF" and image_data[8:12] == b"WEBP":
            mime_type = "image/webp"
            ext = "webp"
        
        # DMXAPI /images/edits uses multipart form-data
        files = [
            ("image", (f"image.{ext}", image_data, mime_type)),
            ("prompt", (None, request.prompt)),
            ("model", (None, model)),
            ("n", (None, str(request.n))),
            ("size", (None, request.size)),
        ]
        
        if request.quality:
            files.append(("quality", (None, request.quality)))
        
        resp_fmt = request.response_format
        if resp_fmt == "bytes":
            resp_fmt = "b64_json"
        files.append(("response_format", (None, resp_fmt)))
        
        if mask_data:
            files.append(("mask", ("mask.png", mask_data, "image/png")))
        
        if request.extra_params:
            if "output_format" in request.extra_params:
                files.append(("output_format", (None, request.extra_params["output_format"])))
            if "moderation" in request.extra_params:
                files.append(("moderation", (None, request.extra_params["moderation"])))
        
        try:
            response = await self.client.post(
                "/images/edits",
                files=files,
            )
            
            # If multipart fails, try JSON with image param on /images/generations
            if response.status_code == 400:
                error_text = response.text
                if "multipart" in error_text.lower() or "json_marshal" in error_text.lower():
                    print(f"[DMXAPI] /images/edits multipart failed, trying /images/generations with image param")
                    return await self._edit_via_generations(request, image_data, mask_data, model, mime_type)
            
            response.raise_for_status()
            result = response.json()
            return self._parse_response(result, model)
            
        except httpx.HTTPStatusError as e:
            # Fallback to /images/generations with image field
            error_text = e.response.text
            if "multipart" in error_text.lower() or "json_marshal" in error_text.lower():
                print(f"[DMXAPI] Falling back to /images/generations with image param")
                return await self._edit_via_generations(request, image_data, mask_data, model, mime_type)
            raise ProviderError(
                f"DMXAPI error: {e.response.text}",
                provider_name=self.name,
                status_code=e.response.status_code,
            )
        except httpx.RequestError as e:
            raise ProviderError(
                f"Network error: {str(e)}",
                provider_name=self.name,
            )
    
    async def _generate_via_edit(
        self,
        request: ImageGenerationRequest,
    ) -> ImageGenerationResponse:
        """Generate image using edit endpoint as fallback for gpt-image-2 with reference."""
        model = self._get_model(request)
        ref_image = request.reference_image

        if not ref_image or not ref_image.startswith("/images/"):
            raise ValueError("Reference image must be a valid file path for edit generation")

        # Read reference image
        ref_path = str(OUTPUT_DIR / ref_path.replace("/images/", "")) if isinstance(ref_image, str) else str(OUTPUT_DIR / ref_image)

        if not Path(ref_path).exists():
            raise FileNotFoundError(f"Reference image not found: {ref_path}")

        with open(ref_path, "rb") as f:
            image_data = f.read()

        # For gpt-image-2, we need to send as file upload to /images/edits
        mime_type = "image/png"
        ext = "png"

        # Detect image type
        if image_data[:3] == b"\xff\xd8\xff":
            mime_type = "image/jpeg"
            ext = "jpg"
        elif image_data[:4] == b"RIFF" and image_data[8:12] == b"WEBP":
            mime_type = "image/webp"
            ext = "webp"

        # DMXAPI /images/edits uses multipart form-data
        files = [
            ("image", (f"reference.{ext}", image_data, mime_type)),
            ("prompt", (None, request.prompt)),
            ("model", (None, model)),
            ("n", (None, str(request.n))),
            ("size", (None, request.size)),
        ]

        if request.quality:
            files.append(("quality", (None, request.quality)))

        resp_fmt = request.response_format
        if resp_fmt == "bytes":
            resp_fmt = "b64_json"
        files.append(("response_format", (None, resp_fmt)))

        if request.extra_params:
            if "output_format" in request.extra_params:
                files.append(("output_format", (None, request.extra_params["output_format"])))
            if "moderation" in request.extra_params:
                files.append(("moderation", (None, request.extra_params["moderation"])))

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
                f"DMXAPI error: {e.response.text}",
                provider_name=self.name,
                status_code=e.response.status_code,
            )

    async def _edit_via_generations(
        self,
        request: ImageGenerationRequest,
        image_data: bytes,
        mask_data: Optional[bytes],
        model: str,
        mime_type: str,
    ) -> ImageGenerationResponse:
        """Fallback: use /images/generations with image as a base64 field."""
        b64_image = base64.b64encode(image_data).decode("utf-8")

        payload = {
            "model": model,
            "prompt": request.prompt,
            "n": request.n,
            "size": request.size,
            "image": f"data:{mime_type};base64,{b64_image}",
        }

        if request.quality:
            payload["quality"] = request.quality

        resp_fmt = request.response_format
        if resp_fmt == "bytes":
            resp_fmt = "b64_json"
        payload["response_format"] = resp_fmt

        if mask_data:
            b64_mask = base64.b64encode(mask_data).decode("utf-8")
            payload["mask"] = f"data:image/png;base64,{b64_mask}"

        if request.extra_params:
            for key in ("output_format", "moderation"):
                if key in request.extra_params:
                    payload[key] = request.extra_params[key]

        try:
            response = await self.client.post(
                "/images/generations",
                json=payload,
            )
            response.raise_for_status()
            result = response.json()
            return self._parse_response(result, model)
        except httpx.HTTPStatusError as e:
            raise ProviderError(
                f"DMXAPI error: {e.response.text}",
                provider_name=self.name,
                status_code=e.response.status_code,
            )
    
    def _parse_response(self, result: dict, model: str) -> ImageGenerationResponse:
        """Parse DMXAPI response into unified format."""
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
