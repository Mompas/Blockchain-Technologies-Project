"""Regression: failed replies must not duplicate completed presentation actions."""
import unittest
from unittest.mock import patch
import present

class RetryTests(unittest.TestCase):
    def test_retries_after_successful_mutation(self):
        lab = present.Lab()
        real = present.exchange
        def lose_reply(peer, path, value=None, **kwargs):
            result = real(peer, path, value, **kwargs)
            if path in ('/mine', '/send'):
                raise TimeoutError('simulated lost response after successful mutation')
            return result
        try:
            for expected_step, balances in [(0, [100, 0, 0]), (1, [100, 0, 0]), (2, [50, 80, 20])]:
                self.assertEqual(lab.step, expected_step)
                with patch('present.exchange', side_effect=lose_reply):
                    with self.assertRaises(TimeoutError):
                        lab.advance({})
                state = lab.advance({})
                self.assertEqual(state['step'], expected_step + 1)
                self.assertEqual([n['balance'] for n in state['nodes']], balances)
                self.assertTrue(state['synced'])
            self.assertEqual(len(lab.transaction['inputs']), 2)
            lab.advance({})
            self.assertTrue(lab.checks['double_spend_rejected'])
        finally:
            lab.stop()

if __name__ == '__main__':
    unittest.main()
