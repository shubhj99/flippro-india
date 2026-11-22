from hashlib import sha256
from unicodedata import normalize

from sqlalchemy import select

from backend.models import Deal, DealLifecycle


def normal_name(name):
    return ' '.join(normalize('NFKC', name).casefold().split())


def deal_identity(market_id, name):
    return sha256(f'{market_id}:{normal_name(name)}'.encode()).hexdigest()


def name_conflict(db, market_id, name, own_id=None):
    candidates = db.execute(select(Deal.id, Deal.name).where(Deal.micromarket_id == market_id))
    return any(deal_id != own_id and normal_name(other_name) == normal_name(name)
               for deal_id, other_name in candidates)


def active_deals():
    return ~Deal.lifecycle.has(DealLifecycle.archived_at.is_not(None))


def is_archived(deal):
    return deal.lifecycle is not None and deal.lifecycle.archived_at is not None


def deal_revision(deal):
    return deal.lifecycle.revision if deal.lifecycle else 1


def provenance(source):
    return {'sample': 'sample', 'pilot': 'published_reference'}.get(source, 'user_entered')


def terms_basis(deal):
    if deal.source == 'user' or (deal.lifecycle and deal.lifecycle.terms_edited):
        return 'user_entered'
    return 'sample' if deal.source == 'sample' else 'planning_assumption'


def touch(deal, *, rename=False):
    if deal.lifecycle is None:
        deal.lifecycle = DealLifecycle(revision=2)
    else:
        deal.lifecycle.revision += 1
    if rename:
        deal.lifecycle.identity = deal_identity(deal.micromarket_id, deal.name)
    return deal.lifecycle
