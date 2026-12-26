"""New synthetic reviewer adapter, calling the original scoped calculation functions."""
from copy import deepcopy
import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from p2slice.current_scope import contradictions
from p2slice.loan_math import _loan_math
from p2slice.wire import digest, decode, Invalid

DAY = '2026-11-01'

def known(value):
    return {'status':'KNOWN', 'source':'SYNTHETIC_DOCUMENT', 'value':value}

def initial():
    return {'decision_time': DAY+'T12:00:00+07:00', 'scope':{'issuer':'SYNTHETIC_A','product':'TERM_LOAN'},
            'assertion':{'field':'loan_terms','scope':{'as_of':DAY,'effective_from':DAY,'effective_to':'2026-11-30','issuer':'SYNTHETIC_A','product':'TERM_LOAN'}},
            'evidence':{'monthly_income':known(5800000),'monthly_obligations':known(1200000),'household_monthly_costs':known(2800000),'irregular_monthly_reserve':known(350000),'cash_need':known(5750000),'loan_terms':known({'principal':6000000,'fees':180000,'monthly_payment':1000000,'tenor_months':8,'fee_treatment':'DEDUCTED'})},'revision':1,'prior_digest':None}

def review(record):
    reasons=contradictions(record,record['assertion'])
    if reasons:
        return {'revision':record['revision'],'digest':digest(record),'status':'REVIEW_REQUIRED','reasons':reasons,'arithmetic':{},'credit_approval':'NOT_EVALUATED'}
    vals=_loan_math(record['evidence'],True)
    gap=vals.get('cash_gap_after_upfront_fees_idr'); monthly=vals.get('monthly_cash_after_stated_costs_idr')
    state='REVIEW_REQUIRED' if gap is None or monthly is None else ('FUNDING_SHORTFALL' if gap>0 else 'MONTHLY_SHORTFALL' if monthly<0 else 'STATED_COSTS_FIT')
    return {'revision':record['revision'],'digest':digest(record),'status':state,'arithmetic':vals,'credit_approval':'NOT_EVALUATED'}

def correct_fee(record,fee,expected_digest):
    if digest(record)!=expected_digest:
        raise ValueError('STALE_REVIEWER_REVISION')
    if type(fee)!=int or not 0<=fee<=record['evidence']['loan_terms']['value']['principal']:
        raise ValueError('INVALID_FEE')
    out=deepcopy(record);out['evidence']['loan_terms']['value']['fees']=fee;out['revision']+=1;out['prior_digest']=expected_digest
    return out

def pair(fee=350000):
    before=initial(); after=correct_fee(before,fee,digest(before))
    return {'before':review(before),'after':review(after),'scope':'SYNTHETIC_APPLICANT_SIDE_ONLY'}

PAGE='''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Applicant cash preparation</title><style>body{margin:auto;max-width:780px;padding:24px;font:17px system-ui;background:#f6f8fa;color:#182b29}section{background:white;border:1px solid #cbd8d4;border-radius:12px;padding:18px;margin:14px 0}input,button{font:inherit;max-width:100%;padding:9px}button{background:#12665b;color:white;border:0;border-radius:7px;cursor:pointer}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px}dl{display:grid;grid-template-columns:1fr auto;gap:8px}dd{margin:0;font-weight:700}small{color:#425c55}strong.hold{color:#9c4022}strong.fit{color:#12665b}</style><h1>Funding and monthly cash are different questions</h1><p>Fictional applicant, IDR. No lending approval, real applicant data or lender policy is evaluated.</p><section><label for="fee">Corrected upfront fee (IDR)</label><p><input id="fee" type="number" min="0" max="6000000" step="1" value="350000"> <button id="apply">Compare correction</button></p><small>Only the fee changes; monthly payment and stated household costs remain the same.</small></section><div class="grid" id="results" aria-live="polite"></div><p id="error" role="alert"></p><small>Original loan arithmetic and applicability functions are called by a new stateless local reviewer adapter. Digest linkage is illustrative, not the original signed revision store.</small><script>const f=document.getElementById('fee'),r=document.getElementById('results'),e=document.getElementById('error');function money(x){return x==null?'UNKNOWN':'Rp '+new Intl.NumberFormat('en-US').format(x)}function render(data){r.replaceChildren();for(const [name,key] of [['Original quote','before'],['Corrected quote','after']]){let row=data[key],a=row.arithmetic,s=document.createElement('section'),h=document.createElement('h2');h.textContent=name;s.append(h);let verdict=document.createElement('strong');verdict.textContent=row.status.replaceAll('_',' ');verdict.className=row.status==='STATED_COSTS_FIT'?'fit':'hold';s.append(verdict);let dl=document.createElement('dl');for(const [label,value] of [['Upfront fee',a.upfront_fees_idr],['Funding after fees',a.net_cash_after_upfront_fees_idr],['Cash need',a.cash_needed_idr],['Funding shortfall (negative = surplus)',a.cash_gap_after_upfront_fees_idr],['Monthly payment',a.quoted_monthly_payment_idr],['Monthly cash remaining',a.monthly_cash_after_stated_costs_idr]]){let dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=label;dd.textContent=money(value);dl.append(dt,dd)}s.append(dl);r.append(s)}}async function apply(){e.textContent='';try{let res=await fetch('/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({fee:Number(f.value)})});if(!res.ok)throw Error('Invalid fee. Enter a whole IDR amount from 0 to 6,000,000.');render(await res.json())}catch(x){e.textContent=x.message}}document.getElementById('apply').addEventListener('click',apply);apply()</script>'''

class Handler(BaseHTTPRequestHandler):
    def send_payload(self, status, typ, payload):
        self.send_response(status); self.send_header('Content-Type',typ); self.send_header('Content-Length',str(len(payload)));self.send_header('Cache-Control','no-store'); self.end_headers();self.wfile.write(payload)
    def do_GET(self):
        if self.path=='/': self.send_payload(200,'text/html; charset=utf-8',PAGE.encode())
        else:self.send_payload(404,'text/plain',b'Not found')
    def do_POST(self):
        if self.path!='/review':self.send_payload(404,'text/plain',b'Not found');return
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=1024:raise ValueError('request size')
            args=decode(self.rfile.read(size),binary64=False)
            if not isinstance(args,dict) or set(args)!={'fee'}:raise ValueError('request shape')
            data=pair(args['fee'])
            self.send_payload(200,'application/json',json.dumps(data,sort_keys=True).encode())
        except (ValueError,TypeError,Invalid):self.send_payload(400,'application/json',b'{"error":"INVALID_REVIEW_INPUT"}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--serve',action='store_true');p.add_argument('--fee',type=int,default=350000);p.add_argument('--port',type=int,default=8766); args=p.parse_args()
    if args.serve: HTTPServer(('127.0.0.1',args.port),Handler).serve_forever()
    else:print(json.dumps(pair(args.fee),indent=2,sort_keys=True))
