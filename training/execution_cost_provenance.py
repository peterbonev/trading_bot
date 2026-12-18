"""Bind linear cost review to the exact reviewed execution mapping (offline)."""
from execution_cost_attribution import need, number, pin, review as cost_review


def bind(attribution, mapping, costs, trusted_cost, contract, trusted_contract):
    """Pure binding stage; attribution must come from the locked journal review.

    Contract metadata and the complete cost roster need independent reviewers.
    No currency conversion, broker authentication or execution authorization.
    """
    need(type(contract) is dict and set(contract) == {'schema','scope_sha256',
         'symbol','quote_currency','quantity_unit','multiplier','kind'} and
         contract['schema'] == 'TBLINEARCONTRACTREVIEW01' and pin(contract) == trusted_contract and
         contract['scope_sha256'] == mapping['scope_sha256'] and
         contract['symbol'] == attribution['symbol'] and contract['kind'] == 'LINEAR_QUOTE' and
         contract['quantity_unit'] == 'CONTRACTS' and contract['quote_currency'] == costs['currency'] and
         number(contract['multiplier']) == number(costs['contract_multiplier']), 'contract provenance')
    need(attribution['mapping_sha256'] == pin(mapping) and
         attribution['execution_heads'] == mapping['heads'], 'execution mapping provenance')
    rows = {}
    for row in mapping['rows']:
        event = row['event']
        if event['kind'] != 'FILL': continue
        seq = event['seq']
        need(type(seq) is int and seq not in rows, 'duplicate fill sequence')
        rows[seq] = row
    for item in costs['fills']:
        row = rows.get(item['event_sequence'])
        need(row is not None and row['source']['native_fill'] == item['native_fill'] and
             number(row['event']['quantity']) == number(item['full_fill_quantity']), 'journal fill quantity provenance')
    result = cost_review(attribution, costs, trusted_cost)
    return dict(result, contract_review_sha256=trusted_contract,
                execution_heads=attribution['execution_heads'], mapping_sha256=pin(mapping),
                journal_quantity_bound=True)


def review(session, scope, mapping, evidence, request, trusted_request,
           costs, trusted_cost, contract, trusted_contract):
    from multifill_execution_attribution import review as attribute
    actual = attribute(session, scope, mapping, evidence, request, trusted_request)
    result = bind(actual, mapping, costs, trusted_cost, contract, trusted_contract)
    state = session.status()
    need(not state['unresolved'] and [state['head'],state['allocation_head']] == actual['execution_heads'] and
         list(session.store.committed) == actual['execution_heads'], 'execution changed during cost review')
    return result
