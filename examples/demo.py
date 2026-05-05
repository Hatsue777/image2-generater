"""Demo script for image generation SDK."""

import asyncio
import os

from image_gen.client import ImageGenClient


async def demo_openai():
    """Demo: Generate image with OpenAI DALL-E 3."""
    print("=" * 50)
    print("Demo: OpenAI DALL-E 3")
    print("=" * 50)
    
    client = ImageGenClient()
    client.register_openai(api_key=os.getenv("OPENAI_API_KEY", "your-api-key"))
    
    try:
        response = await client.generate(
            provider="openai",
            prompt="一幅宁静的日本庭园，樱花飘落，水墨画风格",
            size="1024x1024",
            quality="high",
            style="vivid",
            model="dall-e-3",
        )
        
        print(f"Provider: {response.provider}")
        print(f"Model: {response.model}")
        print(f"Created: {response.created}")
        
        for i, img in enumerate(response.data):
            print(f"\nImage {i + 1}:")
            if img.url:
                print(f"  URL: {img.url}")
            if img.revised_prompt:
                print(f"  Revised prompt: {img.revised_prompt}")
                
    except Exception as e:
        print(f"Error: {e}")
    finally:
        await client.close()


async def demo_stability():
    """Demo: Generate image with Stability AI."""
    print("\n" + "=" * 50)
    print("Demo: Stability AI SD3")
    print("=" * 50)
    
    client = ImageGenClient()
    client.register_stability(api_key=os.getenv("STABILITY_API_KEY", "your-api-key"))
    
    try:
        response = await client.generate(
            provider="stability",
            prompt="A serene Japanese garden with cherry blossoms, watercolor painting",
            size="1024x1024",
            model="sd3.5-large",
            negative_prompt="blurry, low quality, distorted",
            seed=42,
        )
        
        print(f"Provider: {response.provider}")
        print(f"Model: {response.model}")
        print(f"Created: {response.created}")
        
        for i, img in enumerate(response.data):
            print(f"\nImage {i + 1}:")
            if img.b64_json:
                print(f"  Base64 length: {len(img.b64_json)} chars")
            if img.seed:
                print(f"  Seed: {img.seed}")
                
    except Exception as e:
        print(f"Error: {e}")
    finally:
        await client.close()


async def demo_generic_provider():
    """Demo: Generate image with generic OpenAI-compatible provider."""
    print("\n" + "=" * 50)
    print("Demo: Generic OpenAI-compatible Provider (e.g., Silicon Flow)")
    print("=" * 50)
    
    client = ImageGenClient()
    client.register_generic(
        name="siliconflow",
        api_key=os.getenv("SILICONFLOW_API_KEY", "your-api-key"),
        base_url="https://api.siliconflow.cn/v1",
    )
    
    try:
        response = await client.generate(
            provider="siliconflow",
            prompt="一幅宁静的日本庭园，樱花飘落",
            size="1024x1024",
            model="black-forest-labs/FLUX.1-schnell",
        )
        
        print(f"Provider: {response.provider}")
        print(f"Model: {response.model}")
        
        for i, img in enumerate(response.data):
            print(f"\nImage {i + 1}:")
            if img.url:
                print(f"  URL: {img.url}")
                
    except Exception as e:
        print(f"Error: {e}")
    finally:
        await client.close()


async def demo_fallback():
    """Demo: Generate with automatic fallback."""
    print("\n" + "=" * 50)
    print("Demo: Auto-fallback across providers")
    print("=" * 50)
    
    client = ImageGenClient()
    client.register_openai(api_key=os.getenv("OPENAI_API_KEY", "your-api-key"))
    client.register_stability(api_key=os.getenv("STABILITY_API_KEY", "your-api-key"))
    
    try:
        # Try OpenAI first, fallback to Stability if it fails
        response = await client.generate_with_fallback(
            prompt="A serene Japanese garden with cherry blossoms",
            providers=["openai", "stability"],
            size="1024x1024",
        )
        
        print(f"Success with provider: {response.provider}")
        print(f"Model: {response.model}")
        
        for i, img in enumerate(response.data):
            if img.url:
                print(f"  Image {i + 1} URL: {img.url}")
                
    except Exception as e:
        print(f"All providers failed: {e}")
    finally:
        await client.close()


async def demo_context_manager():
    """Demo: Using async context manager."""
    print("\n" + "=" * 50)
    print("Demo: Async context manager")
    print("=" * 50)
    
    async with ImageGenClient() as client:
        client.register_openai(api_key=os.getenv("OPENAI_API_KEY", "your-api-key"))
        
        try:
            response = await client.generate(
                provider="openai",
                prompt="A cute cat wearing a samurai helmet, digital art",
                size="1024x1024",
            )
            print(f"Generated with {response.provider}: {response.model}")
        except Exception as e:
            print(f"Error: {e}")


async def main():
    """Run all demos."""
    print("Image Generation SDK Demo")
    print("Set your API keys as environment variables to test:\n")
    print("  - OPENAI_API_KEY")
    print("  - STABILITY_API_KEY")
    print("  - SILICONFLOW_API_KEY\n")
    
    # Uncomment the demos you want to run:
    
    # await demo_openai()
    # await demo_stability()
    # await demo_generic_provider()
    # await demo_fallback()
    # await demo_context_manager()
    
    print("\nDemos are commented out. Uncomment the ones you want to run.")
    print("Make sure to set the corresponding API keys first!")


if __name__ == "__main__":
    asyncio.run(main())
