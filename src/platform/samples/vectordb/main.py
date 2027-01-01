"""Food e-shop product search API with platform-vectordb.

Products are embedded at startup and searched with dense or hybrid (vector plus keyword)
ranking. The keyword embedder is a local demo; replace it with a real embedding provider
for meaningful semantic search. Set ESHOP_VECTOR_STORE=qdrant to use Qdrant in memory.

    uv run python src/platform/samples/vectordb/main.py --port 8008
"""

import argparse

import uvicorn
from eshop.app import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="Food e-shop product search API")
    parser.add_argument("--port", type=int, default=8008)
    args = parser.parse_args()
    uvicorn.run(create_app(), host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
