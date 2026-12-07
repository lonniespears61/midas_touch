import tempfile
import unittest
from pathlib import Path
from midas_core.options import option_trade_outcome
from midas_core.orchestrator import PaperOrchestrator

class OptionsAndOrchestratorTests(unittest.TestCase):
    def test_option_uses_executable_sides_and_all_costs(self):
        result=option_trade_outcome({"bid":1.0,"ask":1.10,"timestamp":"a"},
                                    {"bid":1.25,"ask":1.35,"timestamp":"b"},
                                    fees=1.0,slippage=2.0)
        self.assertEqual(result["true_net"],12.0)

    def test_missing_quote_never_estimates(self):
        self.assertFalse(option_trade_outcome({"bid":1,"ask":None,"timestamp":"a"},
                                              {"bid":2,"ask":2.1,"timestamp":"b"})["complete"])

    def test_orchestration_is_idempotent_and_retriable(self):
        with tempfile.TemporaryDirectory() as d:
            with PaperOrchestrator(Path(d)/"state.db") as runner:
                runner.enqueue("x","Cronkite",{"a":1}); runner.enqueue("x","Cronkite",{"a":2})
                self.assertEqual(len(runner.pending()),1)
                runner.claim_next(["Cronkite"])
                runner.fail("x","temporary",max_attempts=2)
                self.assertEqual(runner.pending()[0]["attempts"],1)
                runner.claim_next(["Cronkite"])
                runner.fail("x","terminal",max_attempts=2)
                self.assertEqual(runner.pending(),[])

if __name__=="__main__": unittest.main()
