from sqlalchemy.exc import IntegrityError

from backend.models import Deal, DealComp, MicroMarket, PartnerVendor, PipelineItem, SeedRun
from backend.schemas import City, UnderwritingInput
from backend.services.rera_adapter import SimulatedRegistry

# Fictional assets with market-specific underwriting fixtures. Prices are in lakh.
# City, micromarket, asset, tier, price, circle, exit, sqft, rent, liquidity days,
# growth bps, registered-sale median per sqft, construction, commercial.
DEALS = (
    (City.mumbai, 'Lower Parel', 'Mahalaxmi Textile Quarter', 1, 248, 240, 310, 1150, 114000, 44, 720, 24900, False, False),
    (City.pune, 'Hinjawadi', 'Hinjawadi Tech Park Suite', 1, 116, 112, 149, 1420, 103000, 52, 810, 9710, False, True),
    (City.bengaluru, 'Whitefield', 'Whitefield Courtyard House', 1, 128, 122, 164, 1380, 51000, 38, 980, 10820, False, False),
    (City.gurugram, 'Golf Course Extension', 'Aravalli Business Centre', 1, 184, 177, 226, 1850, 142000, 47, 860, 11650, False, True),
    (City.hyderabad, 'Financial District', 'Nanakramguda Trade Centre', 1, 142, 140, 181, 1720, 119000, 50, 930, 9700, False, True),
    (City.noida, 'Sector 150', 'Sector 150 Garden Residence', 1, 94, 104, 126, 1260, 0, 61, 880, 8870, True, False),
    (City.thane, 'Ghodbunder Road', 'Yeoor Hills Residence', 1, 109, 104, 132, 900, 36500, 59, 620, 13450, False, False),
    (City.delhi, 'Dwarka', 'Dwarka Parkside Apartment', 1, 156, 150, 183, 1330, 42000, 56, 560, 12780, False, False),
    (City.lucknow, 'Gomti Nagar Extension', 'Gomti Riverside Apartment', 2, 62, 72, 86, 1110, 23500, 69, 710, 6750, False, False),
    (City.ahmedabad, 'GIFT City', 'Sabarmati Finance Suite', 2, 166, 157, 210, 1470, 127000, 64, 910, 13000, False, True),
    (City.surat, 'Vesu', 'Vesu Garden Flat', 2, 58, 53, 74, 1280, 19500, 65, 640, 5410, False, False),
    (City.jaipur, 'Jagatpura', 'Jagatpura Terraces', 2, 47, 46, 64, 1170, 0, 74, 570, 4830, True, False),
    (City.chennai, 'Perungudi', 'Perungudi Office Loft', 1, 126, 131, 166, 1480, 98000, 57, 650, 10100, False, True),
    (City.kochi, 'Kakkanad', 'Kakkanad Lakeview Apartment', 2, 53, 51, 69, 1120, 23500, 68, 610, 5575, False, False),
    (City.chandigarh, 'Sector 44', 'Sector 44 Corner Residence', 2, 103, 102, 123, 1180, 32000, 64, 510, 9880, False, False),
    (City.mohali, 'Airport Road', 'Aerocity Retail Bay', 2, 71, 68, 93, 780, 56000, 70, 690, 10240, False, True),
    (City.bengaluru, 'Hebbal', 'Hebbal North Lake Residences', 1, 115, 112, 147, 1220, 0, 46, 870, 10900, True, False),
    (City.hyderabad, 'Kokapet', 'Kokapet Ridge Residence', 1, 105, 99, 143, 1290, 0, 55, 990, 9880, True, False),
)

REGISTRY_RECORDS = {
    f'DEMO-{index:04}': (row[0], index not in {6, 12, 17})
    for index, row in enumerate(DEALS, start=1) if index not in {8, 14}
}

PARTNERS = (
    ('Harbour Legal Desk', City.mumbai, 'Legal', 'Title diligence and conveyance review'),
    ('Deccan Appraisal Desk', City.pune, 'Valuation', 'Commercial comparables and collateral assessments'),
    ('East Bengaluru Credit Desk', City.bengaluru, 'Financing', 'Lease rental discounting and credit packaging'),
    ('Aravalli Closing Desk', City.gurugram, 'Execution', 'Escrow coordination and registry appointments'),
    ('Telangana Lease Desk', City.hyderabad, 'Legal', 'Commercial leases and tenant documentation'),
    ('Yamuna Collateral Desk', City.noida, 'Valuation', 'Authority leasehold and residential valuations'),
    ('Dwarka Transaction Desk', City.delhi, 'Execution', 'Possession handover and municipal record checks'),
    ('Gomti Title Desk', City.lucknow, 'Legal', 'Title chain and revenue record review'),
    ('Sabarmati Capital Desk', City.ahmedabad, 'Financing', 'Structured credit and commercial mortgages'),
    ('Amber Valuation Desk', City.jaipur, 'Valuation', 'Residential inspections and comparable transactions'),
    ('Coromandel Credit Desk', City.chennai, 'Financing', 'Commercial cash-flow underwriting'),
    ('Malabar Handover Desk', City.kochi, 'Execution', 'Occupancy evidence and handover coordination'),
)

PIPELINE = (
    ('Screening', 'Acquisitions', 'Review asking price against the Lower Parel comp set.'),
    ('Diligence', 'Legal', 'Review lease assignment and tenant documentation.'),
    ('Financing', 'Credit', 'Confirm indicative lending terms and DSCR.'),
    ('Closing', 'Execution', 'Confirm escrow and settlement checklist.'),
    ('Closed', 'Portfolio', 'Track the first scheduled rent and maintenance payment.'),
    ('Diligence', 'Acquisitions', 'Reconcile authority valuation and project filings.'),
)


def seed(session):
    seed_once(session, 'initial-market-fixtures-v1', _insert_fixtures)


def seed_once(session, version, insert_fixtures):
    if session.get(SeedRun, version):
        return
    try:
        session.add(SeedRun(version=version))
        session.flush()
        insert_fixtures(session)
        session.commit()
    except IntegrityError:
        session.rollback()
        if not session.get(SeedRun, version):
            raise
    except Exception:
        session.rollback()
        raise


def _insert_fixtures(session):
    registry = SimulatedRegistry(REGISTRY_RECORDS)
    for index, row in enumerate(DEALS, start=1):
        city, market, name, tier, price, circle, exit_price, sqft, rent, days, growth, median, uc, commercial = row
        market_record = MicroMarket(city=city, name=market, tier=tier, median_price_sqft=median,
                                    liquidity_days=days, annual_growth_bps=growth)
        terms = UnderwritingInput(
            city=city, agreement_price=price * 100_000, circle_rate_value=circle * 100_000,
            exit_price=exit_price * 100_000, area_sqft=sqft, monthly_rent=rent,
            monthly_maintenance=((sqft * 6 + 500) // 1000) * 1000, holding_months=18 + (index % 5),
            capital_renovation_cost=renovation_allowance(commercial, uc),
            construction_status='under_construction' if uc else 'ready_oc_received',
            seller_residency='nri' if index in (5, 11) else 'resident',
            buyer_profile='female' if index % 3 == 0 else 'male',
            up_authority_surcharge=city in {City.noida, City.lucknow},
        )
        number = None if index in {8, 14} else f'DEMO-{index:04}'
        comps = [DealComp(name=f'{market} comp {j}', area_sqft=sqft + size_delta,
                          sale_price=(sqft + size_delta) * (median + rate_delta), months_ago=age)
                 for j, (size_delta, rate_delta, age) in enumerate(((-55, -340, 2), (20, 25, 4), (85, 410, 7)), 1)]
        audit = registry.verify(city, number).as_dict() if index % 4 != 0 else None
        deal = Deal(name=name, market=market_record, asset_type='commercial' if commercial else 'residential',
                    terms=terms.model_dump(mode='json'), rera_number=number, rera_audit=audit, source='sample', comps=comps)
        session.add(deal)
        if index <= len(PIPELINE):
            stage, owner, next_action = PIPELINE[index - 1]
            session.add(PipelineItem(deal=deal, stage=stage, owner=owner, next_action=next_action))
    session.add_all(PartnerVendor(name=name, city=city, category=category, specialty=specialty)
                    for name, city, category, specialty in PARTNERS)


def renovation_allowance(commercial, under_construction):
    if under_construction:
        return 0
    return 450_000 if commercial else 260_000
