from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class NotificationBase(BaseModel):
    type: str
    title: str
    body: str


class NotificationRead(NotificationBase):
    id: int
    budget_id: Optional[int] = None
    created_at: datetime
    read: bool
    read_at: Optional[datetime] = None

    class Config:
        from_attributes = True