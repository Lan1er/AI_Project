"""LangChain interface to the same ranked chunks as the desktop preview."""

from typing import Literal

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import ConfigDict, Field

from .index import CourseIndex
from .ranking import POOL


class CourseRetriever(BaseRetriever):
    model_config = ConfigDict(arbitrary_types_allowed=True)
    index: CourseIndex
    topic: int | None = None
    mode: Literal["advanced", "hybrid", "keyword", "dense"] = "advanced"
    limit: int = Field(default=6, ge=1, le=2 * POOL)

    def _get_relevant_documents(self, query, *, run_manager):
        hits = self.index.search(query, self.topic, self.mode, self.limit)
        return [
            Document(
                page_content=hit.text,
                metadata={
                    "course_id": self.index.course,
                    "document_id": hit.doc,
                    "source": hit.filename,
                    "location": hit.location,
                    "cosine": hit.similarity,
                    "keyword_rank": hit.keyword_rank,
                    "chunk_id": hit.pid,
                    "dense_rank": hit.dense_rank,
                    "matched": list(hit.matched),
                    "term_count": hit.term_count,
                },
            )
            for hit in hits
        ]
