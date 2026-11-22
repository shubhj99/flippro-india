from enum import StrEnum
from decimal import Decimal
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StrictInt, model_validator


class City(StrEnum):
    mumbai = 'Mumbai'
    pune = 'Pune'
    thane = 'Thane'
    bengaluru = 'Bengaluru'
    delhi = 'Delhi'
    gurugram = 'Gurugram'
    noida = 'Noida'
    lucknow = 'Lucknow'
    hyderabad = 'Hyderabad'
    ahmedabad = 'Ahmedabad'
    surat = 'Surat'
    jaipur = 'Jaipur'
    chennai = 'Chennai'
    kochi = 'Kochi'
    chandigarh = 'Chandigarh'
    mohali = 'Mohali'


class Buyer(StrEnum):
    male = 'male'
    female = 'female'
    joint = 'joint'
    corporate = 'corporate'


class Construction(StrEnum):
    under_construction = 'under_construction'
    ready = 'ready_oc_received'


class Residency(StrEnum):
    resident = 'resident'
    nri = 'nri'


class Asset(StrEnum):
    residential = 'residential'
    commercial = 'commercial'


class Persona(StrEnum):
    value = 'value_flipper'
    income = 'income_investor'
    conservative = 'capital_preserver'
    growth = 'growth_investor'


class Stage(StrEnum):
    screening = 'Screening'
    diligence = 'Diligence'
    financing = 'Financing'
    closing = 'Closing'
    closed = 'Closed'


class PartnerCategory(StrEnum):
    legal = 'Legal'
    valuation = 'Valuation'
    finance = 'Financing'
    execution = 'Execution'


Money = Annotated[Decimal, Field(ge=0, le=Decimal('1000000000000'), decimal_places=2, allow_inf_nan=False)]
Price = Annotated[Money, Field(gt=0)]
Rate = Annotated[Decimal, Field(ge=0, le=1, decimal_places=6, allow_inf_nan=False)]
Label = Annotated[str, Field(min_length=1, max_length=100)]
Months = Annotated[StrictInt, Field(ge=1, le=120)]


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class UnderwritingInput(Input):
    city: City
    agreement_price: Price
    circle_rate_value: Price
    exit_price: Price
    area_sqft: Price
    buyer_profile: Buyer = Buyer.male
    construction_status: Construction = Construction.ready
    seller_residency: Residency = Residency.resident
    up_authority_surcharge: bool = False
    builder_transfer_fee_per_sqft: Money = Decimal(150)
    nri_tds_rate: Annotated[Rate, Field(ge=Decimal('.13'), le=Decimal('.1495'))] = Decimal('.13')
    lower_deduction_rate: Rate | None = None
    holding_months: Months = 21
    marginal_tax_rate: Rate = Decimal('.30')
    buy_brokerage_pct: Rate = Decimal('.01')
    sell_brokerage_pct: Rate = Decimal('.01')
    capital_renovation_cost: Money = Decimal(0)
    ltv_pct: Annotated[Rate, Field(lt=Decimal('.90'))] = Decimal('.60')
    annual_interest_rate: Rate = Decimal('.095')
    monthly_maintenance: Money = Decimal(0)
    monthly_rent: Money = Decimal(0)
    vacancy_pct: Rate = Decimal('.05')
    lrd_ltv_pct: Rate = Decimal('.65')
    lrd_interest_rate: Rate = Decimal('.09')
    lrd_tenor_months: Months = 120
    lrd_min_dscr: Annotated[Decimal, Field(ge=1, le=5, decimal_places=4)] = Decimal('1.25')

    @model_validator(mode='after')
    def check_transaction(self):
        if self.lower_deduction_rate is not None and (
            self.seller_residency != Residency.nri or self.lower_deduction_rate > self.nri_tds_rate
        ):
            raise ValueError('Certificate rate applies to an NRI seller and cannot exceed the modeled full rate.')
        if self.up_authority_surcharge and self.city not in {City.noida, City.lucknow}:
            raise ValueError('Authority surcharge applies only to the supported UP markets.')
        return self


class CompCreate(Input):
    name: Label
    area_sqft: Annotated[StrictInt, Field(gt=0, le=10_000_000)]
    sale_price: Annotated[StrictInt, Field(gt=0, le=1_000_000_000_000)]
    months_ago: Annotated[StrictInt, Field(ge=0, le=120)]


class CompChange(CompCreate):
    id: Annotated[StrictInt, Field(gt=0)] | None = None


PILOT_CITIES = (City.delhi, City.gurugram)


def public_reference_url(url):
    if not url:
        return False
    try:
        parts = urlsplit(str(url))
        return (parts.scheme in {'https', 'http'} and bool(parts.hostname)
                and parts.username is None and parts.password is None and not (parts.query or parts.fragment))
    except ValueError:
        return False


class PilotEvidence(Input):
    thesis: Annotated[str, Field(min_length=1, max_length=400)]
    diligence: Annotated[str, Field(min_length=1, max_length=300)]
    source_url: HttpUrl | None = None

    @model_validator(mode='after')
    def check_source(self):
        if self.source_url and not public_reference_url(self.source_url):
            raise ValueError('Use a public source URL without credentials, query parameters, or a fragment.')
        return self


class DealCreate(Input):
    name: Label
    micromarket_id: Annotated[StrictInt, Field(gt=0)]
    asset_type: Asset
    terms: UnderwritingInput
    rera_number: Annotated[str, Field(min_length=3, max_length=64, pattern=r'^[A-Za-z0-9/-]+$')] | None = None
    comps: Annotated[list[CompCreate], Field(max_length=20)] = Field(default_factory=list)
    pilot_evidence: PilotEvidence | None = None

    @model_validator(mode='after')
    def check_pilot_city(self):
        if self.pilot_evidence and self.terms.city not in PILOT_CITIES:
            raise ValueError('Pilot evidence is supported in Delhi and Gurugram.')
        return self


class DealUpdate(Input):
    revision: Annotated[StrictInt, Field(ge=1)]
    name: Label | None = None
    terms: UnderwritingInput | None = None
    comps: Annotated[list[CompChange], Field(max_length=20)] | None = None

    @model_validator(mode='after')
    def check_changes(self):
        if self.name is None and self.terms is None and not self.comps:
            raise ValueError('Supply a name, underwriting terms, or comparable changes.')
        ids = [item.id for item in self.comps or [] if item.id is not None]
        if len(ids) != len(set(ids)):
            raise ValueError('A comparable may be updated only once per request.')
        return self


class ScenarioCreate(Input):
    name: Label
    deal_id: Annotated[StrictInt, Field(gt=0)] | None = None
    deal_revision: Annotated[StrictInt, Field(gt=0)] | None = None
    inputs: UnderwritingInput


class PipelineCreate(Input):
    deal_id: Annotated[StrictInt, Field(gt=0)]
    stage: Stage = Stage.screening
    owner: Label
    next_action: Annotated[str, Field(min_length=1, max_length=280)]


class PipelineUpdate(Input):
    stage: Stage | None = None
    owner: Label | None = None
    next_action: Annotated[str, Field(min_length=1, max_length=280)] | None = None

    @model_validator(mode='after')
    def check_patch(self):
        if not self.model_fields_set or any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError('Supply at least one non-null update.')
        return self


class EconomicsInput(Input):
    annual_transactions: Annotated[int, Field(ge=1, le=100_000)] = 120
    average_deal_value: Price = Decimal(12_500_000)
    b2b_share: Rate = Decimal('.65')
    b2b_take_rate: Rate = Decimal('.012')
    b2c_take_rate: Rate = Decimal('.018')
    annual_growth: Rate = Decimal('.30')
    annual_fixed_cost: Money = Decimal(8_500_000)
    cost_per_deal: Money = Decimal(18_000)
    annual_cost_growth: Rate = Decimal('.10')
