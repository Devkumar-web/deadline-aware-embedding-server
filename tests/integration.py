import asyncio
import json
from pathlib import Path
import sys
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from service import ROOT, service


def reference(texts):
    tok = Tokenizer.from_file(str(ROOT / "assets/tokenizer.json"))
    tok.no_padding()
    tok.no_truncation()
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 1
    session = ort.InferenceSession(
        str(ROOT / "assets/model.onnx"), opt, providers=["CPUExecutionProvider"]
    )
    vectors = []
    for text in texts:
        ids = np.array([tok.encode(text).ids], dtype=np.int64)
        (hidden,) = session.run(
            None,
            dict(
                input_ids=ids,
                attention_mask=np.ones_like(ids),
                token_type_ids=np.zeros_like(ids),
            ),
        )
        v = hidden[0].mean(axis=0)
        vectors.append(v / np.linalg.norm(v))
    return vectors


async def main():
    words = [
        "Reset my password",
        "Where is the rabbit hiding?",
        "Café 東京",
        "word " * 254,
    ]
    gold = reference(words)
    errors = []
    for policy in ("single", "fifo", "length"):
        async with service(policy, wait_us=15000) as (client, url):

            async def post(body):
                async with client.post(url + "/embed", json=body) as r:
                    return r.status, await r.json()

            replies = await asyncio.gather(
                *(post({"text": t, "deadline_ms": 3000}) for t in words)
            )
            for (code, r), expected in zip(replies, gold):
                assert code == 200 and len(r["embedding"]) == 384, (code, r)
                v = np.array(r["embedding"])
                errors.append(float(abs(v - expected).max()))
                np.testing.assert_allclose(v, expected, rtol=0, atol=1e-5)
                assert abs(np.linalg.norm(v) - 1) < 1e-5
            if policy == "fifo":
                assert any(r["batch_size"] > 1 for _, r in replies)
            for body, code in [
                ({}, 400),
                ({"text": "  "}, 400),
                ({"text": "x", "deadline_ms": True}, 400),
                ({"text": "x " * 255}, 422),
                ({"text": "x" * 8193}, 413),
                ([], 400),
            ]:
                assert (await post(body))[0] == code
            async with client.post(url + "/embed", data=b"{") as r:
                assert r.status == 400
            async with client.post(url + "/embed", data=b"x" * 17000) as r:
                assert r.status == 413
    async with service("single", capacity=1, batch=1) as (client, url):

        async def one():
            async with client.post(
                url + "/embed", json={"text": "word " * 240, "deadline_ms": 1}
            ) as r:
                return r.status

        codes = await asyncio.gather(*(one() for _ in range(64)))
        assert 504 in codes and 429 in codes, codes
        async with client.post(
            url + "/embed", json={"text": "healthy", "deadline_ms": 1000}
        ) as r:
            assert r.status == 200
        async with client.get(url + "/metrics") as r:
            assert (await r.json())["pending"] == 0
    print(
        json.dumps(
            dict(
                policies=3,
                vector_checks=len(errors),
                max_abs_error=max(errors),
                overload="429 and 504 observed, then recovered",
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
