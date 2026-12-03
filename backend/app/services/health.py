import asyncio
import logging

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


async def check_db(session: AsyncSession) -> bool:
    try:
        async with asyncio.timeout(2):
            await session.execute(text("SELECT 1"))
        return True
    except (SQLAlchemyError, TimeoutError):
        logger.exception("Database health check failed")
        return False
