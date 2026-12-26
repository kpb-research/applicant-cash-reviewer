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

_UNCHANGED = object()


def pair(fee=350000, *, monthly_obligations=_UNCHANGED):
    before = initial()
    after = correct_fee(before, fee, digest(before))
    # Omission is the legacy fee-only contract. Explicit null is missing evidence.
    if monthly_obligations is not _UNCHANGED:
        if type(monthly_obligations) is not int or not 0 <= monthly_obligations < 10**15:
            raise ValueError('INVALID_MONTHLY_OBLIGATIONS')
        after['evidence']['monthly_obligations'] = known(monthly_obligations)
    return {'before': review(before), 'after': review(after),
            'scope': 'SYNTHETIC_APPLICANT_SIDE_ONLY'}


PAGE = r'''<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Applicant cash preparation</title>
<style>
  * { box-sizing: border-box }
  body { margin: auto; padding: 32px 22px; max-width: 1000px; background: #f5f7f6;
         color: #192e30; font: 16px/1.45 system-ui, sans-serif }
  h1, h2, p, dl { margin: 0 }
  h1 { font-size: clamp(26px, 4vw, 36px); letter-spacing: -.035em; line-height: 1.2 }
  h2 { font-size: 21px; letter-spacing: -.02em }
  small, .muted, dt { color: #465e61 }
  small { display: block; font-size: 14px }
  .intro { margin: 8px 0 22px }
  section, form { padding: 20px; background: white; border: 1px solid #cedbd8; border-radius: 12px }
  .fields, #results { display: grid; gap: 16px; grid-template-columns: 1fr 1fr }
  .fields { grid-template-columns: 1fr 1fr auto; align-items: end; margin-bottom: 9px }
  label { font-weight: 600; font-size: 15px }
  input, button { font: inherit; border-radius: 7px; min-height: 46px }
  input { display: block; width: 100%; margin-top: 6px; padding: 8px 12px;
          font-size: 18px; font-weight: 500; color: inherit; border: 1px solid #849d98 }
  input[aria-invalid=true] { border: 2px solid #a44122 }
  button { padding: 10px 18px; background: #106052; color: white; border: 0; cursor: pointer; font-weight: 600 }
  button:hover { background: #07483e }
  :focus-visible { outline: 3px solid #2474ae; outline-offset: 3px }
  #error:not(:empty) { margin-top: 8px; font-weight: 600; color: #96331c }
  #results { margin: 16px 0; align-items: start }
  #current { border-top: 4px solid #106052; padding-top: 17px }
  .summary { font-weight: 650; margin: 3px 0 16px }
  dl { display: grid; grid-template-columns: 1fr auto; gap: 6px 12px; font-size: 15px }
  dl + dl, .check { margin-top: 14px; padding-top: 14px; border-top: 1px solid #dae3e1 }
  dd { margin: 0; font-variant-numeric: tabular-nums; text-align: right; font-weight: 550 }
  .total { font-size: 17px; font-weight: 700 }
  .hold { color: #9c3619 }
  .fit { color: #076251 }
  .check p { font-size: 15px; margin-top: 4px }
  .basis { margin-bottom: 8px; font-size: 15px }
  @media (max-width: 740px) {
    body { padding: 20px 14px }
    section, form { padding: 16px }
    #current { order: -1; padding-top: 13px }
    .fields, #results { grid-template-columns: minmax(0, 1fr); gap: 12px }
    .intro { margin-bottom: 14px }
    .total { font-size: 16px }
    dl { grid-template-columns: minmax(0, 1fr) fit-content(57%); gap: 6px 8px }
    dd { overflow-wrap: anywhere }
  }
</style>
<main>
  <h1>Cash at payout and each month</h1>
  <p class="intro">Compare a fictional applicant’s costs in rupiah. This checks cash only. Loan approval is not assessed.</p>
  <form id="compare" novalidate>
    <div class="fields">
      <label>Upfront fee (IDR)
        <input id="fee" type="number" inputmode="numeric" required min="0" max="6000000" step="1"
          value="350000" aria-describedby="hint error">
      </label>
      <label>Other monthly obligations (IDR)
        <input id="obligations" type="number" inputmode="numeric" required min="0" max="999999999999999" step="1"
          value="1200000" aria-describedby="hint error">
      </label>
      <button id="apply" type="submit">Compare correction</button>
    </div>
    <small id="hint">Use whole rupiah. Exclude the new payment from other obligations. Enter 0 only if confirmed.</small>
    <p id="error" role="alert"></p>
  </form>
  <div id="results">
    <section id="original" aria-label="Original quote"></section>
    <section id="current" aria-label="Current comparison" aria-live="polite" aria-atomic="true"></section>
  </div>
  <p id="basis" class="basis"></p>
  <small>Each comparison starts from the same synthetic quote. No changes are saved or sent to a lender.</small>
</main>
<script>
const field = id => document.getElementById(id);
const fee = field('fee'), obligations = field('obligations');
const original = field('original'), current = field('current'), error = field('error');
const money = value => 'Rp ' + value.toLocaleString('en-US');
let generation = 0;

function el(tag, text, style = '') {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = style;
  return node;
}

function amounts(rows) {
  const list = document.createElement('dl');
  for (const [name, value, style] of rows) {
    list.append(el('dt', name, style), el('dd', money(value), style));
  }
  return list;
}

function render(section, row) {
  const reference = section === original;
  const a = row.arithmetic;
  const gap = a.cash_gap_after_upfront_fees_idr;
  const monthly = a.monthly_cash_after_stated_costs_idr;
  const heading = el('h2', reference ? 'Original quote' : 'Corrected comparison');
  if (row.status === 'REVIEW_REQUIRED' || gap == null || monthly == null) {
    section.replaceChildren(heading, el('p', 'Check the quote date and missing costs before comparing.', 'hold'));
    return;
  }
  const funding = gap > 0 ? 'Funding shortfall' : gap < 0 ? 'Funding surplus' : 'Exact funding match';
  const cash = monthly < 0 ? 'Monthly shortfall' : 'Monthly cash remaining';
  const summary = gap > 0 && monthly < 0 ? 'Short at payout and each month'
    : gap > 0 ? 'Short at payout' : monthly < 0 ? 'Short each month'
    : monthly === 0 ? 'Stated costs fit with no monthly buffer' : 'Stated costs fit';
  section.replaceChildren(heading,
    el('p', reference ? 'Reference only' : summary,
      'summary ' + (reference ? 'muted' : gap > 0 || monthly < 0 ? 'hold' : 'fit')),
    amounts([
      ['Upfront fee', a.upfront_fees_idr],
      ['Funding after fees', a.net_cash_after_upfront_fees_idr],
      ['Cash needed', a.cash_needed_idr],
      [funding, Math.abs(gap), gap > 0 ? 'total hold' : 'total fit']
    ]),
    amounts([
      ['Other obligations', a.existing_monthly_commitments_idr],
      ['Monthly payment', a.quoted_monthly_payment_idr],
      [cash, Math.abs(monthly), monthly < 0 ? 'total hold' : 'total fit']
    ])
  );
  if (reference) {
    field('basis').textContent = 'Fixed for both comparisons. ' +
      money(a.quoted_principal_idr) + ' principal, ' + a.tenor_months + ' monthly payments. ' +
      'Each month starts with ' + money(a.monthly_income_idr) + ' income, less ' +
      money(a.monthly_living_costs_idr) + ' living costs and ' +
      money(a.monthly_irregular_cost_reserve_idr) + ' set aside for irregular costs.';
    return;
  }
  const check = el('div', '', 'check');
  check.append(el('strong', 'What to check next'));
  if (gap > 0) check.append(el('p', 'Verify the deduction on the quote. The payout falls ' +
    money(gap) + ' short of the cash needed.'));
  if (monthly < 0) check.append(el('p', 'Check recurring payments against your statements. The monthly budget is short by ' +
    money(-monthly) + '. The one-time payout is separate.'));
  if (gap <= 0 && monthly >= 0) check.append(el('p',
    'Confirm the quoted deduction and match recurring payments to your latest statements.'));
  if (gap === 0) check.append(el('p', 'Any extra deduction would leave a funding gap.'));
  if (monthly === 0) check.append(el('p', 'Recheck irregular costs. There is no monthly cushion.'));
  section.append(check);
}

function withdraw(message) {
  current.replaceChildren(el('h2', 'No current assessment'), el('p', message, 'muted'));
  error.textContent = '';
}

function valid(input) {
  return input.validity.valid && /^[0-9]+$/.test(input.value);
}

for (const input of [fee, obligations]) {
  input.addEventListener('input', () => {
    generation++;
    input.removeAttribute('aria-invalid');
    const missing = input === fee
      ? 'Check the upfront deduction on the quote. Enter 0 only if there is no fee.'
      : 'Check your statements for recurring payments. Enter 0 only if there are none.';
    withdraw(input.value ? 'Compare again after checking both amounts.' : missing);
  });
}

async function apply() {
  const request = ++generation;
  const feeText = fee.value, obligationsText = obligations.value;
  withdraw('Checking the two amounts…');
  const bad = [fee, obligations].find(input => !valid(input));
  if (bad) {
    withdraw('Complete both amounts to compare.');
    bad.setAttribute('aria-invalid', 'true');
    error.textContent = bad === fee
      ? 'Invalid fee. Check the quote and enter 0 to 6,000,000 in whole rupiah.'
      : 'Check your statements. Enter other monthly obligations as 0 or a positive whole amount of up to 15 digits.';
    bad.focus();
    return;
  }
  const live = () => request === generation && fee.value === feeText &&
    obligations.value === obligationsText && valid(fee) && valid(obligations);
  try {
    const res = await fetch('/review', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({fee: fee.valueAsNumber, monthly_obligations: obligations.valueAsNumber})
    });
    if (!res.ok) throw Error();
    const data = await res.json();
    if (!live()) return;
    render(original, data.before);
    render(current, data.after);
  } catch {
    if (!live()) return;
    withdraw('Check both entries and compare again.');
    error.textContent = 'The comparison did not finish. Your entries are still here.';
  }
}

field('compare').addEventListener('submit', event => {
  event.preventDefault();
  apply();
});
apply();
</script>
</html>'''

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
            if not isinstance(args, dict) or set(args) not in ({'fee'}, {'fee', 'monthly_obligations'}):
                raise ValueError('request shape')
            data = pair(**args)
            self.send_payload(200,'application/json',json.dumps(data,sort_keys=True).encode())
        except (ValueError,TypeError,Invalid):self.send_payload(400,'application/json',b'{"error":"INVALID_REVIEW_INPUT"}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--serve',action='store_true');p.add_argument('--fee',type=int,default=350000);p.add_argument('--port',type=int,default=8766); args=p.parse_args()
    if args.serve: HTTPServer(('127.0.0.1',args.port),Handler).serve_forever()
    else:print(json.dumps(pair(args.fee),indent=2,sort_keys=True))
