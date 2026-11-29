import chromadb
from google import genai
from app.config import settings

SRE_RUNBOOKS = [
    {
        "id": "RB-SLA-01",
        "text": (
            "RB-SLA-01 (Incident Severity & Response SLAs): "
            "SEV-1 indicates complete microservice outage, payment failure, or active data loss; mandatory response SLA is 15 minutes and requires immediate service restart or rollback. "
            "SEV-2 indicates high latency (>800ms) or degraded performance affecting >10% of traffic; response SLA is 1 hour. "
            "SEV-3 indicates minor non-blocking warnings; triaged during business hours with NO_ACTION."
        ),
    },
    {
        "id": "RB-DB-01",
        "text": (
            "RB-DB-01 (PostgreSQL Connection Pool Exhaustion): "
            "Symptoms include 'too many clients already', 'connection timeout', or HTTP 503 spikes on auth-api or payment-gateway. "
            "Root cause is leaked DB connections or traffic surge. Recommended remediation: RESTART_SERVICE to flush stale pool connections."
        ),
    },
    {
        "id": "RB-MEM-02",
        "text": (
            "RB-MEM-02 (Container OOMKilled & Memory Leak Recovery): "
            "Symptoms include Exit Code 137, heap exhaustion, or JVM/Python worker crashes under sustained load. "
            "Recommended remediation: RESTART_SERVICE immediately to reclaim leaked heap memory, followed by heap dump inspection."
        ),
    },
    {
        "id": "RB-DEPLOY-03",
        "text": (
            "RB-DEPLOY-03 (Bad Release & Spike After Deployment): "
            "Symptoms include sudden HTTP 500 Internal Server Error or NullPointer/KeyError exceptions immediately following a recent version rollout. "
            "Recommended remediation: ROLLBACK_DEPLOY to restore the previous stable container image."
        ),
    },
    {
        "id": "RB-CACHE-04",
        "text": (
            "RB-CACHE-04 (Search Index & Redis Cache Stampede): "
            "Symptoms include search-index latency exceeding 1500ms, Redis connection refused, or CPU >90% during peak traffic. "
            "Recommended remediation: SCALE_REPLICAS to absorb read burst and warm cache nodes."
        ),
    },
]

_client = genai.Client(api_key=settings.GEMINI_API_KEY)
_chroma = chromadb.PersistentClient(path=str(settings.CHROMA_DIR))


def _embed_text(text: str) -> list[float]:
    res = _client.models.embed_content(model=settings.EMBED_MODEL, contents=text)
    return res.embeddings[0].values


def get_runbook_collection():
    collection = _chroma.get_or_create_collection(
        name="sre_runbooks", metadata={"hnsw:space": "cosine"}
    )
    if collection.count() == 0:
        collection.add(
            ids=[rb["id"] for rb in SRE_RUNBOOKS],
            documents=[rb["text"] for rb in SRE_RUNBOOKS],
            embeddings=[_embed_text(rb["text"]) for rb in SRE_RUNBOOKS],
        )
    return collection


def search_runbooks(query: str, top_k: int = 2) -> list[dict]:
    """Semantic search over persistent ChromaDB SRE runbooks."""
    collection = get_runbook_collection()
    query_vec = _embed_text(query)
    results = collection.query(query_embeddings=[query_vec], n_results=top_k)

    matches: list[dict] = []
    for idx, doc_id in enumerate(results["ids"][0]):
        distance = results["distances"][0][idx]
        matches.append(
            {
                "runbook_id": doc_id,
                "similarity": round(1.0 - distance, 4),
                "content": results["documents"][0][idx],
            }
        )
    return matches