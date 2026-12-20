from sqlalchemy import BigInteger, CheckConstraint, SmallInteger
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ProfileState(Base):
    """One local owner. Inferred preferences are rebuilt from the active answers."""

    __tablename__ = "profile_state"
    __table_args__ = (CheckConstraint("id = 1", name="one_local_profile"),)

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    version: Mapped[int] = mapped_column(BigInteger, server_default="0")
    overrides: Mapped[dict[str, str]] = mapped_column(JSONB, server_default="{}")
    forgotten_through: Mapped[dict[str, int]] = mapped_column(JSONB, server_default="{}")
