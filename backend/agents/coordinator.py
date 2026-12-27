from backend.agents.researcher import ResearchAgent
from backend.agents.retriever_agent import RetrieverAgent
from backend.agents.summarizer import SummarizerAgent
from backend.agents.verifier import VerifierAgent
from backend.agents.citation_agent import CitationAgent
from backend.agents.reporter import ReporterAgent
from backend.rag.vector_store import VectorStore
from backend.rag.chunker import TextChunker
from backend.utils.logger import logger
from langchain_core.documents import Document


class CoordinatorAgent:
    def __init__(self):
        self.researcher   = ResearchAgent()
        self.vector_store = VectorStore()
        self.chunker      = TextChunker()
        self.retriever    = RetrieverAgent(self.vector_store)
        self.summarizer   = SummarizerAgent()
        self.verifier     = VerifierAgent()
        self.citation_gen = CitationAgent()
        self.reporter     = ReporterAgent()

        self.status   = "Idle"
        self.progress = 0

    def run_research_workflow(self, topic: str) -> dict:
        try:
            # ── Reset state for fresh run ──────────────────────────────────
            self.vector_store.reset()

            # ── 1. Web Research ────────────────────────────────────────────
            self._update("Searching web sources…", 10)
            search_results = self.researcher.run(topic)

            if not search_results:
                raise RuntimeError("No live sources available; try again later.")

            # ── 2. Ingest into Vector Store ────────────────────────────────
            self._update("Ingesting data into vector memory…", 30)
            documents = []
            for r in search_results:
                if isinstance(r, dict) and r.get("content"):
                    documents.append(Document(
                        page_content=r["content"],
                        metadata={
                            "url":    r.get("url",    "#"),
                            "title":  r.get("title",  "Unknown"),
                            "author": r.get("author", ""),
                        }
                    ))
                else:
                    logger.warning(f"Skipping malformed search result: {r}")

            if documents:
                chunks = self.chunker.split_documents(documents)
                self.vector_store.add_documents(chunks)
            else:
                logger.warning("No documents to ingest — pipeline will use minimal context.")

            # ── 3. Context Retrieval ───────────────────────────────────────
            self._update("Retrieving relevant context…", 50)
            context = self.retriever.get_context(topic, k=5)

            # ── 4. Summarisation & Insights ────────────────────────────────
            self._update("Summarising and synthesising findings…", 65)
            summary  = self.summarizer.run(topic, context)
            insights = self.summarizer.extract_insights(summary)

            # ── 5. Verification ────────────────────────────────────────────
            self._update("Verifying and fact-checking…", 80)
            verification = self.verifier.run(topic, summary)
            if not isinstance(verification, dict):
                verification = {"verified_content": summary, "confidence_score": 60}

            # ── 6. Citations ───────────────────────────────────────────────
            self._update("Generating citations…", 90)
            citations = self.citation_gen.run(search_results)

            # ── 7. Final Report ────────────────────────────────────────────
            self._update("Writing final report…", 95)
            report_data = self.reporter.run(
                topic,
                verification.get("verified_content", summary),
                insights,
                citations,
            )

            self._update("Research complete", 100)

            return {
                "topic":         topic,
                "report":        report_data,
                "confidence":    verification.get("confidence_score", 0),
                "sources_count": len(search_results),
                "sources":       [
                    {"title": r.get("title", ""), "url": r.get("url", "#")}
                    for r in search_results
                ],
            }

        except RuntimeError as exc:
            if str(exc) not in {"Remote embeddings unavailable", "Research provider unavailable"}:
                raise
            sources = [r for r in search_results if r.get("content") and
                       r.get("url", "").startswith(("https://", "http://"))]
            if not sources:
                raise
            excerpts = [f"[{i}] {r['content'][:160]}" for i, r in enumerate(sources, 1)]
            report = {
                "title": f"Source digest: {topic}",
                "abstract": "AI inference unavailable. These are unverified web search excerpts.",
                "key_findings": "\n\n".join(excerpts),
                "insights": excerpts,
                "references": [f"{r.get('title', '')} — {r['url']}" for r in sources],
            }
            self._update("Source digest ready (AI unavailable)", 100)
            return {"topic": topic, "report": report, "confidence": None,
                    "sources_count": len(sources),
                    "sources": [{"title": r.get("title", ""), "url": r["url"]} for r in sources]}
        except Exception as exc:
            self.status   = f"Error: {exc}"
            self.progress = 0
            logger.error(f"Research workflow failed: {exc}", exc_info=True)
            raise

    def _update(self, status: str, progress: int):
        self.status   = status
        self.progress = progress
        logger.info(f"[{progress}%] {status}")

    def get_status(self) -> dict:
        return {"status": self.status, "progress": self.progress}
