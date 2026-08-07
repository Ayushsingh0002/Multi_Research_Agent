from backend.services.web_search import WebSearchService
from backend.utils.logger import logger

class ResearchAgent:
    def __init__(self):
        self.search_service = WebSearchService()

    def run(self, topic):
        logger.info(f"Research Agent starting search for: {topic}")
        raw_results = self.search_service.search(topic)
        
        if not raw_results:
            logger.error("WebSearchService returned no results.")
            return []

        # Simple deduplication and cleaning
        unique_results = []
        seen_urls = set()
        for res in raw_results:
            url = res.get("url", "#")
            if url not in seen_urls:
                unique_results.append(res)
                seen_urls.add(url)
        
        logger.info(f"Research Agent successfully retrieved {len(unique_results)} unique sources.")
        return unique_results
