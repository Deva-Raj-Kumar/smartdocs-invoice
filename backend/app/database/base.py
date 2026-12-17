"""SQLAlchemy 2.0 Declarative Base and cross-dialect column type helpers."""

from sqlalchemy import BigInteger, Integer
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Typed SQLAlchemy 2.0 Declarative Base for all ORM models."""


# BIGINT UNSIGNED on MySQL 8; INTEGER on SQLite so AUTOINCREMENT works in tests.
BigIntPK = BigInteger().with_variant(BIGINT(unsigned=True), "mysql").with_variant(Integer, "sqlite")
UnsignedBigInt = BigInteger().with_variant(BIGINT(unsigned=True), "mysql")
