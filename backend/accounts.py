import os
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .security import USER, router


class Base(DeclarativeBase):
    pass


class Session(Base):
    __tablename__ = "sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    uid: Mapped[int]
    started: Mapped[datetime]
    expires: Mapped[datetime]


engine = create_async_engine(
    os.environ["DATABASE_URL"].replace("postgresql://", "postgresql+psycopg://", 1),
    pool_pre_ping=True,
    pool_size=3,
    max_overflow=2,
)
sessions = async_sessionmaker(engine)


@router.get("/sessions")
async def devices(u=USER):
    """List active sessions for the authenticated account without exposing credentials."""
    async with sessions() as db:
        rows = await db.scalars(
            select(Session)
            .where(Session.uid == u["id"], Session.expires > func.now())
            .order_by(Session.started.desc())
        )
        return [
            dict(
                id=r.id,
                started=r.started,
                expires=r.expires,
                current=r.id == u["session"],
            )
            for r in rows
        ]
