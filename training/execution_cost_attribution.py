"""Offline exact linear-contract cost attribution; no broker or order authority."""
from fractions import Fraction
import hashlib
import json
import re


def need(ok, message):
    if not ok:
        raise ValueError(message)


def pin(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def number(value, signed=False, rational=False):
    pattern = r'-?\d+(?:\.\d+)?' if signed else r'\d+(?:\.\d+)?'
    if rational:
        pattern = r'-?\d+(?:\.\d+|/[1-9]\d*)?'
    need(type(value) is str and len(value) <= 128 and re.fullmatch(pattern, value), 'invalid number')
    return Fraction(value)


def review(attribution, costs, trusted):
    """Costs bind an independently reviewed attribution and complete cost roster.

    Positive commission/funding is a debit; negative is a credit. All amounts
    must already be in the quote currency. Funding is position-specific, not
    allocated across fills. Partial net is not completed-position profit.
    """
    need(type(costs) is dict and set(costs) == {'schema','attribution_sha256','currency',
         'contract_multiplier','contract_kind','fills','funding','coverage'} and
         costs['schema'] == 'TBEXECUTIONCOSTREVIEW01' and pin(costs) == trusted and
         costs['attribution_sha256'] == pin(attribution), 'independent cost review')
    need(attribution.get('schema') == 'TBMULTIFILLATTRIBUTION01' and
         attribution.get('status') in ('OPEN','PARTIAL','CLOSED') and
         costs['coverage'] == 'ALL_COSTS_THROUGH_LAST_FILL' and
         costs['contract_kind'] == 'LINEAR_QUOTE', 'unsupported economics or coverage')
    currency = costs['currency']
    need(type(currency) is str and re.fullmatch(r'[A-Z]{3,8}', currency), 'currency')
    multiplier = number(costs['contract_multiplier'])
    need(multiplier > 0, 'contract multiplier')
    fills, roster, funding = attribution['fills'], costs['fills'], costs['funding']
    need(type(fills) is list and type(roster) is list and type(funding) is list and
         0 < len(fills) == len(roster), 'cost roster coverage')
    seen = set(); commission = Fraction(0); gross = Fraction(0)
    for fill, cost in zip(fills, roster):
        need(type(cost) is dict and set(cost) == {'event_sequence','native_fill',
             'full_fill_quantity','commission','currency'} and
             cost['event_sequence'] == fill['event_sequence'] and
             cost['native_fill'] == fill['native_fill'] and cost['currency'] == currency and
             fill['event_sequence'] not in seen, 'fill cost identity')
        seen.add(fill['event_sequence'])
        qty = number(fill['quantity'], rational=True)
        total = number(cost['full_fill_quantity'])
        need(0 < qty <= total, 'fill cost allocation quantity')
        commission += number(cost['commission'], signed=True)*qty/total
        gross += number(fill['realized_gross'], rational=True)
    need(gross == number(attribution['realized_gross'], rational=True), 'gross conservation')
    ids = set(); carry = Fraction(0)
    for row in funding:
        need(type(row) is dict and set(row) == {'native_id','position_id','executed_ms','amount','currency'} and
             type(row['native_id']) is str and 0 < len(row['native_id']) <= 256 and
             row['native_id'] not in ids and row['position_id'] == attribution['position_id'] and
             type(row['executed_ms']) is int and attribution['opened_ms'] <= row['executed_ms'] <= attribution['last_fill_ms'] and
             row['currency'] == currency, 'funding identity or coverage')
        ids.add(row['native_id']); carry += number(row['amount'], signed=True)
    gross *= multiplier
    net = gross-commission-carry
    closed = attribution['status'] == 'CLOSED'
    remaining = number(attribution['remaining_quantity'], rational=True)
    need(remaining >= 0 and (remaining == 0) == closed, 'position status')
    return dict(schema='TBEXECUTIONCOSTATTRIBUTION01', position_id=attribution['position_id'],
                currency=currency, contract_multiplier=str(multiplier), realized_gross=str(gross),
                allocated_commission=str(commission), funding_debit=str(carry),
                net_through_last_fill=str(net), completed_net=str(net) if closed else None,
                cost_review_sha256=trusted, attribution_sha256=pin(attribution),
                source_authenticated=False, net_qualified=False, training_qualified=False,
                order_authorized=False, production_qualified=False)
