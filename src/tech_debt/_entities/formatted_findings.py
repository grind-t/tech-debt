from pydantic import BaseModel, ConfigDict

from tech_debt._entities.defect import Defect


class FormattedFindings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    result: list[Defect]
