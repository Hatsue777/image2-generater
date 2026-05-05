"""FastAPI backend for AI Image Studio Web App with Generation Chain support."""

import base64
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Optional

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# Add SDK to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from image_gen.client import ImageGenClient
from image_gen.core.exceptions import ImageGenError, ProviderError, ValidationError

TWOFISHAI_PROVIDER = "twofishai"
TWOFISHAI_BASE_URL = "https://twofishai.com/v1"
TWOFISHAI_API_KEY = os.getenv("TWOFISHAI_API_KEY", "")
DEFAULT_PROVIDER = TWOFISHAI_PROVIDER
DEFAULT_MODEL = "gpt-image-2"

app = FastAPI(title="AI Image Studio API", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

client: Optional[ImageGenClient] = None


def register_default_providers(image_client: ImageGenClient) -> None:
    if not TWOFISHAI_API_KEY:
        return
    image_client.register_generic(
        name=TWOFISHAI_PROVIDER,
        api_key=TWOFISHAI_API_KEY,
        base_url=TWOFISHAI_BASE_URL,
        timeout=180,
    )

# Directories
OUTPUT_DIR = Path(__file__).parent / "output"
OUTPUT_DIR.mkdir(exist_ok=True)
WEB_DIR = Path(__file__).parent / "web"
CHAIN_FILE = Path(__file__).parent / "chain_store.json"


# --- Generation Chain Storage ---

def load_chains() -> dict:
    """Load generation chains from JSON file."""
    if CHAIN_FILE.exists():
        with open(CHAIN_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"chains": {}, "active_chain": None}


def save_chains(data: dict):
    """Save generation chains to JSON file."""
    with open(CHAIN_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# --- Request/Response Models ---

class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=32000)
    size: str = Field("1024x1024")
    quality: str = Field("high")
    output_format: str = Field("png")
    output_compression: Optional[int] = Field(None, ge=0, le=100)
    moderation: str = Field("low")
    n: int = Field(1, ge=1, le=4)
    # Chain support
    chain_id: Optional[str] = Field(None, description="Chain ID to append to")
    parent_node_id: Optional[str] = Field(None, description="Parent node ID in the chain")
    # Reference image support
    reference_image: Optional[str] = Field(None, description="Reference image URL path (e.g., /images/xxx.png)")
    reference_image_base64: Optional[str] = Field(None, description="Reference image as base64 data URI")
    reference_image_name: Optional[str] = Field(None, description="Reference image filename")


class EditRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=32000)
    reference_image: str = Field(..., description="Reference image path (e.g., /images/xxx.png)")
    size: str = Field("1024x1024")
    quality: str = Field("high")
    output_format: str = Field("png")
    moderation: str = Field("low")
    n: int = Field(1, ge=1, le=4)
    chain_id: Optional[str] = None
    parent_node_id: Optional[str] = None


class ImageData(BaseModel):
    id: str
    url: Optional[str] = None
    revised_prompt: Optional[str] = None


class GenerateResponse(BaseModel):
    success: bool
    images: list[ImageData] = []
    model: str = ""
    provider: str = ""
    created: int = 0
    chain_id: Optional[str] = None
    node_id: Optional[str] = None
    error: Optional[str] = None


class HealthResponse(BaseModel):
    status: str
    provider: str
    model: str


class ChainNode(BaseModel):
    id: str
    parent_id: Optional[str] = None
    image_url: Optional[str] = None
    prompt: str = ""
    size: str = "1024x1024"
    quality: str = "high"
    output_format: str = "png"
    revised_prompt: Optional[str] = None
    created_at: float = 0
    is_reference: bool = False
    children: list[str] = []


class ChainDetail(BaseModel):
    id: str
    name: str = ""
    root_node_id: Optional[str] = None
    nodes: dict[str, ChainNode] = {}
    created_at: float = 0
    updated_at: float = 0


# --- Startup / Shutdown ---

@app.on_event("startup")
async def startup():
    global client
    client = ImageGenClient()
    register_default_providers(client)
    print(f"[Startup] Registered provider: {DEFAULT_PROVIDER}, model: {DEFAULT_MODEL}")


@app.on_event("shutdown")
async def shutdown():
    global client
    if client:
        await client.close()


# --- Helper: Save image and create chain node ---

def save_image_and_create_node(
    img_b64: Optional[str],
    img_url: Optional[str],
    req_params: dict,
    chain_id: Optional[str],
    parent_node_id: Optional[str],
    output_format: str,
) -> tuple[ImageData, str, str, ChainNode]:
    """Save image to disk and create a chain node."""
    node_id = f"node_{uuid.uuid4().hex[:12]}"
    img_id = f"img_{int(time.time())}_{uuid.uuid4().hex[:6]}"

    img_data = ImageData(id=img_id)

    if img_b64:
        ext = output_format.lower()
        if ext == "jpeg":
            ext = "jpg"
        filename = f"{img_id}.{ext}"
        filepath = OUTPUT_DIR / filename
        image_bytes = base64.b64decode(img_b64)
        with open(filepath, "wb") as f:
            f.write(image_bytes)
        img_data.url = f"/images/{filename}"
    elif img_url:
        img_data.url = img_url

    now = time.time()
    node = ChainNode(
        id=node_id,
        parent_id=parent_node_id,
        image_url=img_data.url,
        prompt=req_params.get("prompt", ""),
        size=req_params.get("size", "1024x1024"),
        quality=req_params.get("quality", "high"),
        output_format=output_format,
        revised_prompt=None,
        created_at=now,
        is_reference=False,
        children=[],
    )

    return img_data, node_id, img_id, node


def add_node_to_chain(store: dict, chain_id: str, node: ChainNode):
    """Add a node to a chain and update parent's children list."""
    if chain_id not in store["chains"]:
        now = time.time()
        store["chains"][chain_id] = {
            "id": chain_id,
            "name": f"Chain {len(store['chains']) + 1}",
            "root_node_id": node.id,
            "nodes": {},
            "created_at": now,
            "updated_at": now,
        }

    chain = store["chains"][chain_id]
    chain["nodes"][node.id] = node.model_dump()
    chain["updated_at"] = time.time()

    # Update parent's children
    if node.parent_id and node.parent_id in chain["nodes"]:
        if node.id not in chain["nodes"][node.parent_id]["children"]:
            chain["nodes"][node.parent_id]["children"].append(node.id)

    # Set root if first node
    if not node.parent_id and not chain.get("root_node_id"):
        chain["root_node_id"] = node.id

    store["active_chain"] = chain_id


# --- API Endpoints ---

@app.get("/api/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(status="ok", provider=DEFAULT_PROVIDER, model=DEFAULT_MODEL)


@app.post("/api/generate", response_model=GenerateResponse)
async def generate_image(req: GenerateRequest):
    if not client:
        raise HTTPException(status_code=503, detail="Service not initialized")

    extra_params = {}
    if req.output_compression is not None:
        extra_params["output_compression"] = req.output_compression

    try:
        start_time = time.time()

        # Determine reference image data (if any)
        ref_image_data = None
        has_ref = False

        if req.reference_image_base64:
            # Base64 uploaded image
            b64_data = req.reference_image_base64
            if b64_data.startswith("data:"):
                # Remove data:image/xxx;base64, prefix
                b64_data = b64_data.split(",", 1)[1]
            ref_image_data = base64.b64decode(b64_data)
            has_ref = True
        elif req.reference_image:
            # URL path to previously generated image
            ref_path = req.reference_image
            if ref_path.startswith("/images/"):
                ref_path = str(OUTPUT_DIR / ref_path.replace("/images/", ""))

            if not Path(ref_path).exists():
                raise HTTPException(status_code=400, detail=f"Reference image not found: {req.reference_image}")

            with open(ref_path, "rb") as f:
                ref_image_data = f.read()
            has_ref = True

        if ref_image_data is not None:
            response = await client.edit(
                provider=DEFAULT_PROVIDER,
                prompt=req.prompt,
                image_data=ref_image_data,
                n=req.n,
                size=req.size,
                quality=req.quality,
                response_format="b64_json",
                model=DEFAULT_MODEL,
                extra_params=extra_params,
            )
        else:
            response = await client.generate(
                provider=DEFAULT_PROVIDER,
                prompt=req.prompt,
                n=req.n,
                size=req.size,
                quality=req.quality,
                response_format="b64_json",
                model=DEFAULT_MODEL,
                extra_params=extra_params,
            )

        elapsed = time.time() - start_time
        print(f"[Generate] prompt='{req.prompt[:50]}...' size={req.size} ref={'yes' if has_ref else 'no'} elapsed={elapsed:.1f}s")

        # Determine chain_id
        chain_id = req.chain_id or f"chain_{uuid.uuid4().hex[:8]}"

        # Store chain data
        store = load_chains()

        images = []
        node_ids = []
        for i, img in enumerate(response.data):
            req_params = {
                "prompt": req.prompt,
                "size": req.size,
                "quality": req.quality,
            }
            img_data, node_id, img_id, node = save_image_and_create_node(
                img_b64=img.b64_json if hasattr(img, 'b64_json') else None,
                img_url=img.url if hasattr(img, 'url') else None,
                req_params=req_params,
                chain_id=chain_id,
                parent_node_id=req.parent_node_id,
                output_format=req.output_format,
            )
            img_data.revised_prompt = img.revised_prompt if hasattr(img, 'revised_prompt') else None
            node.revised_prompt = img_data.revised_prompt
            node.is_reference = has_ref

            # First image uses parent_node_id, subsequent ones use first node as parent
            if i > 0:
                node.parent_id = node_ids[0]

            add_node_to_chain(store, chain_id, node)
            node_ids.append(node.id)
            images.append(img_data)

        save_chains(store)

        return GenerateResponse(
            success=True,
            images=images,
            model=response.model or DEFAULT_MODEL,
            provider=response.provider,
            created=response.created,
            chain_id=chain_id,
            node_id=node_ids[0] if node_ids else None,
        )

    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ProviderError as e:
        raise HTTPException(status_code=502, detail=f"Provider error: {str(e)}")
    except ImageGenError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unexpected error: {str(e)}")


@app.post("/api/edit", response_model=GenerateResponse)
async def edit_image(req: EditRequest):
    """Edit an image using a reference image (img2img)."""
    if not client:
        raise HTTPException(status_code=503, detail="Service not initialized")

    try:
        # Read reference image
        ref_path = req.reference_image
        if ref_path.startswith("/images/"):
            ref_path = str(OUTPUT_DIR / ref_path.replace("/images/", ""))

        if not Path(ref_path).exists():
            raise HTTPException(status_code=400, detail=f"Reference image not found: {req.reference_image}")

        with open(ref_path, "rb") as f:
            image_data = f.read()

        start_time = time.time()
        response = await client.edit(
            provider=DEFAULT_PROVIDER,
            prompt=req.prompt,
            image_data=image_data,
            size=req.size,
            quality=req.quality,
            response_format="b64_json",
            model=DEFAULT_MODEL,
        )
        elapsed = time.time() - start_time
        print(f"[Edit] prompt='{req.prompt[:50]}...' ref={req.reference_image} elapsed={elapsed:.1f}s")

        chain_id = req.chain_id or f"chain_{uuid.uuid4().hex[:8]}"
        store = load_chains()

        images = []
        node_ids = []
        for i, img in enumerate(response.data):
            req_params = {
                "prompt": req.prompt,
                "size": req.size,
                "quality": req.quality,
            }
            img_data, node_id, img_id, node = save_image_and_create_node(
                img_b64=img.b64_json if hasattr(img, 'b64_json') else None,
                img_url=img.url if hasattr(img, 'url') else None,
                req_params=req_params,
                chain_id=chain_id,
                parent_node_id=req.parent_node_id,
                output_format=req.output_format,
            )
            img_data.revised_prompt = img.revised_prompt if hasattr(img, 'revised_prompt') else None
            node.revised_prompt = img_data.revised_prompt
            node.is_reference = True

            if i > 0:
                node.parent_id = node_ids[0]

            add_node_to_chain(store, chain_id, node)
            node_ids.append(node.id)
            images.append(img_data)

        save_chains(store)

        return GenerateResponse(
            success=True,
            images=images,
            model=response.model or DEFAULT_MODEL,
            provider=response.provider,
            created=response.created,
            chain_id=chain_id,
            node_id=node_ids[0] if node_ids else None,
        )

    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ProviderError as e:
        raise HTTPException(status_code=502, detail=f"Provider error: {str(e)}")
    except ImageGenError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unexpected error: {str(e)}")


@app.get("/api/chains")
async def list_chains():
    """List all generation chains."""
    store = load_chains()
    chains = []
    for cid, chain in store.get("chains", {}).items():
        node_count = len(chain.get("nodes", {}))
        chains.append({
            "id": cid,
            "name": chain.get("name", ""),
            "node_count": node_count,
            "created_at": chain.get("created_at", 0),
            "updated_at": chain.get("updated_at", 0),
        })
    chains.sort(key=lambda x: x["updated_at"], reverse=True)
    return {"chains": chains, "active_chain": store.get("active_chain")}


@app.get("/api/chains/{chain_id}")
async def get_chain(chain_id: str):
    """Get a specific chain with all its nodes."""
    store = load_chains()
    if chain_id not in store.get("chains", {}):
        raise HTTPException(status_code=404, detail="Chain not found")
    return store["chains"][chain_id]


@app.delete("/api/chains/{chain_id}")
async def delete_chain(chain_id: str):
    """Delete a chain."""
    store = load_chains()
    if chain_id in store.get("chains", {}):
        del store["chains"][chain_id]
        if store.get("active_chain") == chain_id:
            store["active_chain"] = None
        save_chains(store)
    return {"success": True}


@app.get("/api/sizes")
async def get_supported_sizes():
    return {
        "sizes": [
            {"value": "auto", "label": "Auto", "desc": "Auto select"},
            {"value": "1024x1024", "label": "1:1", "desc": "1024x1024"},
            {"value": "1536x1024", "label": "3:2", "desc": "Landscape"},
            {"value": "1024x1536", "label": "2:3", "desc": "Portrait"},
            {"value": "2048x2048", "label": "2K 1:1", "desc": "2048x2048"},
            {"value": "2048x1152", "label": "2K 16:9", "desc": "Landscape"},
        ]
    }


# --- Static Files ---
app.mount("/images", StaticFiles(directory=str(OUTPUT_DIR)), name="images")
app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
