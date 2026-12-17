"""Pydantic v2 schemas for vendors."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict


class VendorResponse(BaseModel):
    """Vendor profile returned by vendor endpoints."""

    id: int
    vendor_name: str
    normalized_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    tax_registration_number: Optional[str] = None
    bank_account_last4: Optional[str] = None
    is_active: bool
    invoice_count: int = 0
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class VendorListResponse(BaseModel):
    """Paginated list of vendors."""

    total: int
    limit: int
    offset: int
    items: List[VendorResponse]
