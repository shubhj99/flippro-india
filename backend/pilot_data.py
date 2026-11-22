from dataclasses import dataclass

from sqlalchemy import select

from backend.models import Deal, MicroMarket, PilotReference
from backend.schemas import City, Construction, UnderwritingInput
from backend.seed_data import seed_once


# Approximate micromarket centres for the overview map, rather than unit coordinates.
MARKET_CENTRES = {
    (City.delhi, 'Dwarka'): (28.589, 77.049),
    (City.delhi, 'Dwarka Sector 14'): (28.602, 77.033),
    (City.delhi, 'Vasant Kunj'): (28.529, 77.155),
    (City.delhi, 'Karkardooma'): (28.648, 77.305),
    (City.gurugram, 'Golf Course Extension'): (28.400, 77.093),
    (City.gurugram, 'Sector 65'): (28.400, 77.093),
    (City.gurugram, 'Sector 66'): (28.385, 77.071),
    (City.gurugram, 'Sector 102'): (28.472, 76.980),
}
CITY_CENTRES = {City.delhi: (28.613, 77.210), City.gurugram: (28.458, 77.028)}


@dataclass(frozen=True)
class ReferenceDeal:
    city: City
    market: str
    name: str
    area: int
    entry: int
    exit_price: int
    circle_value: int
    rent: int
    ready: bool
    source_title: str
    source_url: str
    entry_basis: str
    thesis: str
    diligence: str


REFERENCE_DEALS = (
    ReferenceDeal(
        City.delhi, 'Dwarka Sector 14', 'DDA Sector 14 · Pocket 5 MIG', 1416, 14_569_899,
        18_250_000, 14_000_000, 32_000, True, 'DDA Dwarka auction inventory · 2024',
        'https://dda.gov.in/sites/default/files/Housing_Department/flat_list_of_e-auction_of_dwarka_housing_scheme_2024_updated.pdf',
        '2024 published reserve for F-1205. Reconfirm today’s asking price.',
        'Test a light refurbishment on a mid-income layout using same-pocket resale comparables. The dated reserve gives a reference for negotiation.',
        'Verify resale availability, title, society dues, actual carpet area and condition before using the reserve as an offer anchor.',
    ),
    ReferenceDeal(
        City.delhi, 'Vasant Kunj', 'DDA Vasant Kunj · SFS Category II', 909, 11_500_000,
        14_350_000, 11_000_000, 28_000, True, 'DDA Premium Housing Scheme circular · Jan 2026',
        'https://dda.gov.in/sites/default/files/notice/circular_launch_dda_premium_housing_scheme_2026_online_scheme_through_e-auction.pdf',
        'January 2026 circular reserve. Check revised auction schedules and any resale price.',
        'Screen the compact size and refurbishment budget against nearby renovated SFS units. A lower entry can improve the margin after duties.',
        'Check the revised reserve, allotment and resale status, condition, conversion charges and comparable registered trades.',
    ),
    ReferenceDeal(
        City.delhi, 'Karkardooma', 'DDA Towering Heights · 2 BHK', 1525, 17_836_000,
        22_400_000, 17_200_000, 0, False, 'DDA Towering Heights auction circular · Oct 2025',
        'https://dda.gov.in/sites/default/files/Housing_Department/_updated_circular_dt._17.10.2025_dda_towering_heights_karkardooma.pdf',
        'Low end of the 2025 published RH-02 reserve range. Check the later scheme and exact tower.',
        'Test whether the East Delhi Hub’s transit-oriented location supports the exit assumption after construction GST and carrying costs.',
        'Confirm the tower-specific occupation certificate, GST, final disposal price, transfer terms and any lock-in.',
    ),
    ReferenceDeal(
        City.gurugram, 'Sector 65', 'M3M Golf Estate · Sector 65', 3365, 79_000_000,
        100_000_000, 75_000_000, 155_000, True, 'Haryana real estate appellate order · M3M Golf Estate',
        'https://haryanarera.gov.in/assistancecontrol/viewOrderPdf/Mjc4ODEx',
        'Illustrative acquisition price. The public order identifies the development and a reference unit size.',
        'Test a negotiated purchase in an occupied premium development. The ticket size makes downside coverage and comparable sales especially important.',
        'Verify tower-specific OC, title, maintenance and parking entitlements, realised high-ticket comps and current inventory.',
    ),
    ReferenceDeal(
        City.gurugram, 'Sector 66', 'Emaar Palm Drive · Sector 66', 1950, 34_000_000,
        44_000_000, 33_000_000, 82_000, True, 'Haryana RERA project record · Palm Drive',
        'https://haryanarera.gov.in/view_project/searchprojectDetail/1419',
        'Illustrative acquisition price and size. The regulator page identifies the development.',
        'Test a ready-home renovation case against verified sales in the same tower and layout. Separate the renovation premium from market appreciation.',
        'Check unit-level OC, seller documents, actual condition, transaction comparables, transfer fees and current availability.',
    ),
    ReferenceDeal(
        City.gurugram, 'Sector 102', 'Joyville Gurugram · Phase VI', 1690, 22_500_000,
        30_000_000, 21_000_000, 0, False, 'Haryana RERA project record · Joyville Phase VI',
        'https://haryanarera.gov.in/view_project/searchprojectDetail/1496',
        'Illustrative acquisition price and size. The regulator page identifies the project and phase.',
        'Screen a Dwarka Expressway corridor unit. The model reserves for construction-stage costs until a unit’s possession status is confirmed.',
        'Check the correct phase, occupancy and possession, builder transfer policy, unpaid instalments, and competing tower resale inventory.',
    ),
)


def seed_pilot(session):
    seed_once(session, 'ncr-pilot-references-v1', _insert_pilot)


def _insert_pilot(session):
    for reference in REFERENCE_DEALS:
        market = session.scalar(select(MicroMarket).where(
            MicroMarket.city == reference.city, MicroMarket.name == reference.market,
        ))
        if market is None:
            market = MicroMarket(city=reference.city, name=reference.market, tier=1,
                                 median_price_sqft=reference.entry // reference.area,
                                 liquidity_days=65, annual_growth_bps=0)
        terms = UnderwritingInput(
            city=reference.city, agreement_price=reference.entry, circle_rate_value=reference.circle_value,
            exit_price=reference.exit_price, area_sqft=reference.area, holding_months=24, ltv_pct='.45',
            monthly_rent=reference.rent, monthly_maintenance=reference.area * 5,
            capital_renovation_cost=reference.area * 350 if reference.ready else 0,
            construction_status=Construction.ready if reference.ready else Construction.under_construction,
        )
        session.add(Deal(
            name=reference.name, market=market, terms=terms.model_dump(mode='json'),
            asset_type='residential', source='pilot',
            pilot_reference=PilotReference(
                thesis=reference.thesis, diligence=reference.diligence, source_title=reference.source_title,
                source_url=reference.source_url, entry_basis=reference.entry_basis,
            ),
        ))
