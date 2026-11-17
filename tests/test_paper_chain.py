import importlib.util
import unittest
from pathlib import Path

from midas_core.evaluation import validate_records

ROOT=Path(__file__).resolve().parents[1]

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module); return module

joe=load("joe",Path("agents/05-trader-joe/joe.py"))
warren=load("risk",Path("agents/agent_03_warren/risk.py"))
felix=load("felix",Path("agents/15-felix/felix.py"))
barry=load("barry",Path("agents/06-barry/barry.py"))

class ChainTests(unittest.TestCase):
    def test_traceable_paper_chain(self):
        base=[
            {"id":"p1","agent":"Carnac","type":"output","timestamp":"2026-11-17T10:00:00Z","rules_version":"c1","input_ids":[]},
            {"id":"m1","agent":"Mr. Jones","type":"output","timestamp":"2026-11-17T10:01:00Z","rules_version":"j1","input_ids":[]},
        ]
        decision=joe.record_decision("d1","2026-11-17T10:02:00Z","enter","fixture","joe-v1",["p1"],["m1"])
        risk=warren.Warren().record("r1","2026-11-17T10:03:00Z","d1",500,0,100)
        order={"order_id":"o1","contract_id":"SPY-C","side":"buy_to_open","quantity":1}
        order_record={"id":"o1","agent":"Trader Joe","type":"output","timestamp":"2026-11-17T10:03:30Z","rules_version":"joe-v1","input_ids":["d1"]}
        validation=felix.validate_order("v1","2026-11-17T10:04:00Z",order,{},[],"r1")
        execution=barry.execute_paper("e1","2026-11-17T10:05:00Z",order,validation,risk,1.25)
        self.assertTrue(validate_records(base+[decision,risk,order_record,validation,execution]))

if __name__ == "__main__": unittest.main()
