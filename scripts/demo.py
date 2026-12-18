"""Run a local demo, group replies by native batch and show semantic similarity."""

import asyncio
import math
from service import service


async def main():
    texts = [
        "How can I change my password?",
        "Where can I reset my password?",
        "The rabbit carries a pocket watch.",
        "The old clock in the garden struck noon. " * 18,
    ]
    async with service("length", wait_us=10000) as (client, url):

        async def embed(text):
            async with client.post(
                url + "/embed", json={"text": text, "deadline_ms": 2000}
            ) as r:
                r.raise_for_status()
                return await r.json()

        results = await asyncio.gather(*(embed(t) for t in texts))
        for t, r in zip(texts, results):
            print(
                f"{t[:35]:35} tokens={r['tokens']:3} batch={r['batch']} width={r['width']:3} queue={r['queue_us'] / 1000:.2f}ms"
            )

        def cosine(i, j):
            return math.fsum(
                x * y for x, y in zip(results[i]["embedding"], results[j]["embedding"])
            )

        print(f"Password / password cosine: {cosine(0, 1):.3f}")
        print(f"Password / rabbit cosine:   {cosine(0, 2):.3f}")


if __name__ == "__main__":
    asyncio.run(main())
