"""Services router — read-only in v1."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import current_user
from backend.db import get_session
from backend.models import Service
from backend.schemas import ServicePublic

router = APIRouter(prefix="/services", tags=["services"], dependencies=[Depends(current_user)])


@router.get("", response_model=list[ServicePublic])
async def list_services(session: AsyncSession = Depends(get_session)) -> list[ServicePublic]:
    result = await session.execute(select(Service).order_by(Service.name))
    return [ServicePublic.model_validate(s) for s in result.scalars().all()]


@router.get("/{service_id}", response_model=ServicePublic)
async def get_service(
    service_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> ServicePublic:
    svc = await session.get(Service, service_id)
    if svc is None:
        raise HTTPException(status_code=404, detail="service not found")
    return ServicePublic.model_validate(svc)
