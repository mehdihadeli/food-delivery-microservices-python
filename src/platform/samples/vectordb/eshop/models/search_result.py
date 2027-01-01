from pydantic import BaseModel


class SearchResult(BaseModel):
    matches: list[str]
    explanation: str
