"""Cash boundaries derived independently from the synthetic quote, in whole IDR."""
from copy import deepcopy
from http.client import HTTPConnection
from http.server import HTTPServer
import json
from threading import Thread
import unittest

from examples.reviewer import Handler, initial, pair, review


class Corrections(unittest.TestCase):
    def test_only_two_values_and_revision_link_change(self):
        original = initial()
        first = review(original)
        expected = deepcopy(original)
        expected['revision'] = 2
        expected['prior_digest'] = first['digest']
        expected['evidence']['loan_terms']['value']['fees'] = 250002
        expected['evidence']['monthly_obligations']['value'] = 1650001
        result = pair(250002, monthly_obligations=1650001)
        self.assertEqual(result['before'], first)
        self.assertEqual(result['after'], review(expected))  # includes the complete record digest
        self.assertEqual(initial(), original)
        self.assertEqual(result['after']['credit_approval'], 'NOT_EVALUATED')

    def test_separate_cash_boundaries(self):
        # 6m - 5.75m leaves 250k for fees. 5.8m - 2.8m - 350k - 1m leaves 1.65m.
        for fee in (0, 180000, 249999, 250000, 250001, 250002, 6000000):
            for other in (0, 1200000, 1649998, 1650000, 1650001, 999999999999999):
                with self.subTest(fee=fee, other=other):
                    row = pair(fee, monthly_obligations=other)['after']
                    a = row['arithmetic']
                    self.assertEqual(a['funding_received_idr'], 6000000 - fee)
                    self.assertEqual(a['cash_gap_after_upfront_fees_idr'], fee - 250000)
                    self.assertEqual(a['monthly_cash_after_stated_costs_idr'], 1650000 - other)
                    self.assertEqual(a['quoted_monthly_payment_idr'], 1000000)
                    self.assertEqual(a['scheduled_payments_plus_stated_fees_idr'], 8000000 + fee)
                    self.assertEqual(row['status'], 'FUNDING_SHORTFALL' if fee > 250000 else
                                     'MONTHLY_SHORTFALL' if other > 1650000 else 'STATED_COSTS_FIT')

    def test_no_obligation_coercion_or_implicit_zero(self):
        for value in (None, '', '0', False, True, -1, 1.5, 10**15, [], {}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                pair(180000, monthly_obligations=value)
        self.assertEqual(pair(180000), pair(180000, monthly_obligations=1200000))
        self.assertNotEqual(pair(180000), pair(180000, monthly_obligations=0))

    def test_unusable_obligations_withhold_assessment(self):
        for source in ('MODEL_PROPOSED', 'UNKNOWN'):
            record = initial()
            record['evidence']['monthly_obligations'].update(source=source, value=0)
            result = review(record)
            self.assertEqual(result['status'], 'REVIEW_REQUIRED')
            self.assertEqual(result['arithmetic'], {})


class RequestContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(('127.0.0.1', 0), Handler)
        cls.addClassCleanup(cls.server.server_close)
        thread = Thread(target=cls.server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(cls.server.shutdown)

    def submit(self, data, status):
        conn = HTTPConnection(*self.server.server_address, timeout=3)
        try:
            conn.request('POST', '/review', data, {'Content-Type': 'application/json'})
            response = conn.getresponse()
            self.assertEqual(response.status, status)
            self.assertEqual(response.getheader('Cache-Control'), 'no-store')
            return json.load(response)
        finally:
            conn.close()

    def test_legacy_and_explicit_zero(self):
        fee_only = self.submit('{"fee":180000}', 200)
        self.assertEqual(fee_only, pair(180000))
        zero = self.submit('{"fee":180000,"monthly_obligations":0}', 200)
        self.assertEqual(zero['before'], fee_only['before'])
        self.assertEqual(zero['after']['arithmetic']['monthly_cash_after_stated_costs_idr'], 1650000)

    def test_no_partial_result_for_invalid_edits(self):
        for raw in ('{}', '{"monthly_obligations":0}', '{"fee":null}', '{"fee":""}',
                    '{"fee":1.5}', '{"fee":-1}', '{"fee":6000001}', '{"fee":false}',
                    '{"fee":0,"other":0}', '{"fee":0,"monthly_obligations":0,"monthly_obligations":1}',
                    '{"fee":0,"monthly_obligations":null}', '{"fee":0,"monthly_obligations":""}',
                    '{"fee":0,"monthly_obligations":false}', '{"fee":0,"monthly_obligations":-1}',
                    '{"fee":0,"monthly_obligations":0.1}', '{"fee":0,"monthly_obligations":NaN}',
                    '{"fee":0,"monthly_obligations":1000000000000000}'):
            with self.subTest(raw=raw):
                self.assertEqual(self.submit(raw, 400), {'error': 'INVALID_REVIEW_INPUT'})
