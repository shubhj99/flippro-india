from dataclasses import asdict, dataclass
from typing import Protocol

from backend.schemas import City


@dataclass(frozen=True)
class RegistryAudit:
    source: str
    status: str
    reference: str | None
    checks: dict[str, bool | None]
    detail: str

    def as_dict(self):
        return asdict(self)


class RegistryAdapter(Protocol):
    def verify(self, city: City, registration: str | None) -> RegistryAudit: ...


class SimulatedRegistry:
    def __init__(self, records):
        self.records = dict(records)

    def verify(self, city, registration):
        reference = registration.upper() if registration else None
        record = self.records.get(reference)
        if not reference:
            status, detail = 'missing', 'No registration number supplied.'
            checks = {'registry_match': None, 'jurisdiction_match': None, 'filings_current': None}
        elif record is None:
            status, detail = 'not_found', 'Reference absent from the simulated registry.'
            checks = {'registry_match': False, 'jurisdiction_match': None, 'filings_current': None}
        else:
            jurisdiction, filings_current = record
            matched = city == jurisdiction
            checks = {'registry_match': True, 'jurisdiction_match': matched, 'filings_current': filings_current}
            status = 'matched' if matched and filings_current else 'review'
            detail = ('Sample record matched with current filings.' if status == 'matched'
                      else 'Review a jurisdiction mismatch or overdue filings in the sample record.')
        return RegistryAudit('simulated_registry', status, reference, checks, detail)
