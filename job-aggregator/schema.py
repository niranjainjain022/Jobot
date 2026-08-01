from typing import Optional

from pydantic import BaseModel


class Job(BaseModel):
    id: str
    title: str
    company: str
    location: str
    description: str
    requirements_text: str
    url: str
    posted_date: str
    salary_min: Optional[float]
    salary_max: Optional[float]
    source: str
