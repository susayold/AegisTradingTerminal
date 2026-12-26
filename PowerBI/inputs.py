from pathlib import Path
import csv,sys,calendar
from dataclasses import replace
from datetime import datetime,timedelta
from decimal import Decimal as D

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'packages/aegis_domain'))
from aegis_domain.models import (CurrencyPairConvention, Direction, FxContractSpec,
    MarketDataSnapshot, NdfSettlementSpec, SettlementType, SourceKind)
from aegis_domain.pricing import price_fx_forward


def source(name):
    with (root/'data/sample'/name).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def datasets():
    market=source('market_quotes.csv')
    quotes={(r['pair'],r['tenor'],r['settlement_type']):r for r in market}
    if len(market)!=len(quotes):
        raise ValueError('Ambiguous quote key')
    pricing,book,stress=[],[],[]
    for row in source('portfolio.csv'):
        pair=row['pair']
        q=quotes[pair,row['tenor'],row['settlement_type']]
        base,quote=pair.split('/')
        direction=Direction(row['direction'])
        spec=SettlementType(q['settlement_type'])
        times={k:datetime.fromisoformat(q[k]) for k in ('observed_at','ingested_at','effective_at','expires_at')}
        fields={k:D(q[k]) for k in ('spot_bid','spot_ask','forward_bid','forward_ask','base_discount_factor','quote_discount_factor','basis_bps','liquidity_bps')}
        snap=MarketDataSnapshot(pair=pair,**fields,**times,source_kind=SourceKind(q['source_kind']),
            source_name=q['source_name'],tenor=q['tenor'],cross_source_dispersion_bps=D(q['dispersion_bps']))
        trade=times['observed_at'].date()
        value=trade+timedelta(days=2)
        year,month=divmod(value.month-1+int(q['tenor'][:-1]),12)
        maturity=value.replace(year=value.year+year,month=month+1,day=min(value.day,calendar.monthrange(value.year+year,month+1)[1]))
        ndf=NdfSettlementSpec(base,'Sample fixing',maturity-timedelta(days=2),maturity) if spec==SettlementType.NDF else None
        # Portfolio snapshot has no historic strike. Price new trades at executable quotes.
        strike=snap.forward_ask if direction==Direction.LONG_BASE else snap.forward_bid
        c=FxContractSpec(CurrencyPairConvention(pair,base,quote,True),direction,D(row['notional_base']),
                         strike,trade,value,maturity,spec,ndf,counterparty=row['counterparty'],venue=row['venue'])
        v=price_fx_forward(c,snap)
        if 'USD' not in (base,quote):
            raise ValueError('A quoted USD conversion is required')
        fx=D(1) if quote=='USD' else 1/snap.spot_mid
        exposure=c.notional_base*snap.spot_mid*fx
        key=pair+' '+q['tenor']+' '+('Buy' if direction==Direction.LONG_BASE else 'Sell')
        pricing.append([key,v.opportunity.executable_edge_bps,(snap.forward_ask-snap.forward_bid)/snap.forward_mid*10000,
                        v.present_value_quote*fx,v.fair_forward,strike])
        book.append([key,exposure,D(row['worst_stress_loss_quote'])*fx,v.sensitivities.fx_delta_quote_per_spot_unit*snap.spot_mid*fx/100,
                     v.sensitivities.basis_pv01_quote*fx])
        for shift in [-5,-3,-1,0,1,3,5]:
            mult=1+D(shift)/100
            moved=replace(snap,spot_bid=snap.spot_bid*mult,spot_ask=snap.spot_ask*mult)
            change=(price_fx_forward(c,moved).present_value_quote-v.present_value_quote)*fx
            assert abs(change-shift*book[-1][3])<D('0.00001')
            stress.append([f'{shift+6:02}   {shift:+d}%',key,change,max(D(0),-change),max(D(0),change)])
    return pricing,book,stress
