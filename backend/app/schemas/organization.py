"""Organization response schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class OrganizationSummary(BaseModel):
    """Organization metadata returned to authorized members."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    created_at: datetime
    updated_at: datetime
