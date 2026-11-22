from datetime import datetime, timezone

from sqlalchemy import BigInteger, DateTime, ForeignKey, JSON, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class SeedRun(Base):
    __tablename__ = 'seed_runs'
    version: Mapped[str] = mapped_column(String(30), primary_key=True)


class MicroMarket(Base):
    __tablename__ = 'micromarkets'
    __table_args__ = (UniqueConstraint('city', 'name'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    city: Mapped[str] = mapped_column(String(30), index=True)
    name: Mapped[str] = mapped_column(String(100))
    tier: Mapped[int]
    median_price_sqft: Mapped[int]
    liquidity_days: Mapped[int]
    annual_growth_bps: Mapped[int]


class Deal(Base):
    __tablename__ = 'deals'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    micromarket_id: Mapped[int] = mapped_column(ForeignKey('micromarkets.id'), index=True)
    asset_type: Mapped[str] = mapped_column(String(32))
    terms: Mapped[dict] = mapped_column(JSON)
    rera_number: Mapped[str | None] = mapped_column(String(64))
    rera_audit: Mapped[dict | None] = mapped_column(JSON)
    source: Mapped[str] = mapped_column(String(20), default='user')
    market: Mapped[MicroMarket] = relationship(lazy='joined')
    comps: Mapped[list['DealComp']] = relationship(lazy='selectin', order_by='DealComp.id', cascade='all, delete-orphan')
    pilot_reference: Mapped['PilotReference | None'] = relationship(lazy='joined', cascade='all, delete-orphan')
    lifecycle: Mapped['DealLifecycle | None'] = relationship(lazy='joined')


class DealLifecycle(Base):
    __tablename__ = 'deal_lifecycle'
    deal_id: Mapped[int] = mapped_column(ForeignKey('deals.id'), primary_key=True)
    identity: Mapped[str | None] = mapped_column(String(64), unique=True)
    revision: Mapped[int] = mapped_column(default=1)
    terms_edited: Mapped[bool] = mapped_column(default=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __mapper_args__ = {'version_id_col': revision, 'version_id_generator': False}


class PilotReference(Base):
    __tablename__ = 'pilot_references'
    deal_id: Mapped[int] = mapped_column(ForeignKey('deals.id'), primary_key=True)
    thesis: Mapped[str] = mapped_column(String(400))
    diligence: Mapped[str] = mapped_column(String(300))
    source_title: Mapped[str | None] = mapped_column(String(100))
    source_url: Mapped[str | None] = mapped_column(String(2048))
    entry_basis: Mapped[str | None] = mapped_column(String(220))


class DealComp(Base):
    __tablename__ = 'deal_comps'
    id: Mapped[int] = mapped_column(primary_key=True)
    deal_id: Mapped[int] = mapped_column(ForeignKey('deals.id'), index=True)
    name: Mapped[str] = mapped_column(String(100))
    area_sqft: Mapped[int]
    sale_price: Mapped[int] = mapped_column(BigInteger)
    months_ago: Mapped[int]


class PipelineItem(Base):
    __tablename__ = 'pipeline_items'
    id: Mapped[int] = mapped_column(primary_key=True)
    deal_id: Mapped[int] = mapped_column(ForeignKey('deals.id'), unique=True)
    stage: Mapped[str] = mapped_column(String(32))
    owner: Mapped[str] = mapped_column(String(100))
    next_action: Mapped[str] = mapped_column(String(280))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
    deal: Mapped[Deal] = relationship()


class PartnerVendor(Base):
    __tablename__ = 'partner_vendors'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    city: Mapped[str] = mapped_column(String(30), index=True)
    category: Mapped[str] = mapped_column(String(32))
    specialty: Mapped[str] = mapped_column(String(140))


class SavedScenario(Base):
    __tablename__ = 'saved_scenarios'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    deal_id: Mapped[int | None] = mapped_column(ForeignKey('deals.id'), index=True)
    inputs: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    deal: Mapped[Deal | None] = relationship(lazy='joined')
    snapshot: Mapped['ScenarioSnapshot | None'] = relationship(lazy='joined')


class ScenarioSnapshot(Base):
    __tablename__ = 'scenario_snapshots'
    scenario_id: Mapped[int] = mapped_column(ForeignKey('saved_scenarios.id'), primary_key=True)
    deal_revision: Mapped[int | None]
    model_version: Mapped[str] = mapped_column(String(60))
