import unittest
from ben import audit, render

def prediction(pid="p-1", direction="up", start=100, end=102, complete=True):
    return {"carnac":{"prediction_id":pid,"rules_version":"v1","story_id":"s1","decision":"prediction",
        "direction":direction,"magnitude":"medium","horizon":"minutes-to-hours","rules_fired":[{"rule_id":"r1"}]},
        "market_outcome":{"horizon_complete":complete,"invalidated":False,"start_price":start,"end_price":end,
        "jones_observation_ids":["j1","j2"]}}

def payload():
    return {"mode":"paper","period":"fixture","actual_trading_days_in_month":21,"trading_days_covered":1,
        "monthly_operating_cost":20.59,"daily_true_net_target":10,
        "prediction_evaluations":[prediction("p-1","up",100,102),prediction("p-2","down",100,101)],
        "trades":[
            {"id":"t-1","joe_decision_id":"d-1","prediction_id":"p-1","jones_observation_ids":["j2"],"mode":"paper","status":"closed","gross_pnl":16,"fees":0.25},
            {"id":"t-2","joe_decision_id":"d-2","prediction_id":"p-2","jones_observation_ids":["j3"],"mode":"paper","status":"closed","gross_pnl":-6,"fees":0.25},
            {"id":"t-3","joe_decision_id":"d-3","jones_observation_ids":["j4"],"mode":"paper","status":"open"}],
        "suggested_rules":[{"change_id":"change-1","rule":"Fixture paper rule","evidence":"One fixture pattern.",
            "evidence_ids":["p-1","t-1"],"holdout_test":{"minimum_sample":3,
            "baseline_true_net":[-2,1,-1],"candidate_true_net":[1,2,1]}}]}

class BenTests(unittest.TestCase):
    def test_steady_and_no_prediction_are_distinct(self):
        data = payload()
        steady = prediction("p-1", "hold steady", 100, 100.1)
        legacy = prediction("p-2", "unclear")
        legacy["carnac"]["decision"] = "no-clear-prediction"
        data["prediction_evaluations"] = [steady, legacy]
        summary = audit(data)["prediction_summary"]
        self.assertEqual((summary["hold_steady"], summary["no_predictions"], summary["pending"]), (1, 1, 1))
        steady["carnac"]["steady_band_percent"] = 0.1
        self.assertEqual(audit(data)["prediction_summary"]["successful"], 1)
        steady["market_outcome"]["end_price"] = 100.11
        self.assertEqual(audit(data)["prediction_summary"]["unsuccessful"], 1)

    def test_ben_scores_direction_from_prices(self):
        report=audit(payload()); self.assertEqual(report["prediction_summary"]["successful"],1)
        self.assertEqual(report["prediction_summary"]["unsuccessful"],1)
        self.assertEqual(report["prediction_summary"]["direction_success_rate"],0.5)
        self.assertEqual(report["prediction_results"][0]["observed_move_percent"],2.0)

    def test_magnitude_not_falsely_scored(self):
        report=audit(payload()); self.assertEqual(report["prediction_results"][0]["magnitude_outcome"],"not-assessable")
        self.assertIn("numeric",report["prediction_summary"]["magnitude_scoring"])

    def test_lineage_is_preserved(self):
        line=audit(payload())["lineage"][0]; self.assertEqual(line["prediction_id"],"p-1")
        self.assertEqual(line["joe_decision_id"],"d-1"); self.assertEqual(line["jones_observation_ids"],["j2"])

    def test_prediction_trade_and_decision_results_are_separate(self):
        report=audit(payload()); self.assertIn("prediction_summary",report); self.assertIn("joe_decision_summary",report)
        self.assertIn("trade_summary",report); self.assertEqual(report["joe_decision_summary"]["profitable"],1)

    def test_financial_math_and_cost(self):
        f=audit(payload())["financial_summary"]; self.assertEqual(f["trading_profit"],9.5)
        self.assertEqual(f["allocated_operating_cost"],0.98); self.assertEqual(f["true_net_profit"],8.52)

    def test_actual_incremental_cost_and_pending_cost(self):
        data=payload(); data["cost_records"]=[
            {"id":"compute","actual_amount":1.25},
            {"id":"unknown","actual_amount":None}]
        f=audit(data)["financial_summary"]
        self.assertEqual(f["incremental_actual_cost"],1.25)
        self.assertEqual(f["true_net_profit"],7.27)
        self.assertEqual(f["pending_cost_ids"],["unknown"])

    def test_billed_subscription_and_codex_usage_cover_no_trade_days(self):
        data = payload()
        del data["monthly_operating_cost"]
        data.update(trades=[], suggested_rules=[], trading_days_covered=21)
        data["monthly_bills"] = [
            {"id":"plan", "category":"subscription", "actual_amount":18},
            {"id":"extra", "category":"codex_usage", "actual_amount":3}]
        f = audit(data)["financial_summary"]
        self.assertEqual((f["true_net_profit"], f["target_status"]), (-21, "final"))
        data["trading_days_covered"] = 1
        self.assertEqual(audit(data)["financial_summary"]["true_net_profit"], -1)
        data["monthly_bills"][1]["actual_amount"] = 0
        self.assertEqual(audit(data)["financial_summary"]["monthly_operating_cost"], 18)
        self.assertEqual(audit(data)["financial_summary"]["target_status"], "final")

    def test_unreconciled_or_partial_billing_keeps_target_provisional(self):
        data = payload()
        for baseline in (True, False):
            if not baseline:
                del data["monthly_operating_cost"]
            f = audit(data)["financial_summary"]
            self.assertIsNone(f["target_met"])
            self.assertCountEqual(f["pending_monthly_bills"], ["subscription", "codex_usage"])
        data["monthly_bills"] = [{"id":"plan", "category":"subscription", "actual_amount":None}]
        report = audit(data)
        self.assertCountEqual(report["financial_summary"]["pending_monthly_bills"], ["plan", "codex_usage"])
        self.assertIn("True net profit (provisional)", render(report))

    def test_duplicate_billing_is_rejected(self):
        data = payload()
        bill = {"id":"plan", "category":"subscription", "actual_amount":15}
        data["monthly_bills"] = [bill]
        with self.assertRaises(ValueError): audit(data)
        del data["monthly_operating_cost"]
        data["monthly_bills"].append(bill)
        with self.assertRaises(ValueError): audit(data)
        data["monthly_bills"].pop()
        data["cost_records"] = [bill]
        with self.assertRaises(ValueError): audit(data)

    def test_observed_signal_combinations_use_true_net(self):
        data=payload(); data["outcome_observations"]=[
            {"signal_ids":["war-a","war-b","rumor"],"true_net":8.0}]
        rows=audit(data)["input_output_evaluation"]["combination_results"]
        self.assertEqual(len(rows),7)
        triple=next(r for r in rows if len(r["signal_ids"])==3)
        self.assertEqual(triple["associated_total_true_net_non_additive"],8.0)

    def test_all_wins_and_all_losses_have_expectancy(self):
        data=payload(); data["trades"]=[data["trades"][0]]; data["suggested_rules"]=[]
        self.assertEqual(audit(data)["trade_summary"]["expectancy_per_closed_trade"],15.75)
        data=payload(); data["trades"]=[data["trades"][1]]; data["suggested_rules"]=[]
        self.assertEqual(audit(data)["trade_summary"]["expectancy_per_closed_trade"],-6.25)

    def test_paper_and_live_cannot_mix(self):
        data=payload(); data["trades"][0]["mode"]="live"
        with self.assertRaises(ValueError): audit(data)

    def test_rule_change_activates_and_awaits_acknowledgment(self):
        change=audit(payload())["suggested_rules"][0]; self.assertEqual(change["status"],"active for paper evaluation")
        self.assertEqual(change["acknowledgment"],"pending"); self.assertIn("change-1",render(audit(payload())))

    def test_rule_change_requires_passed_test_and_known_evidence(self):
        data=payload(); data["suggested_rules"][0]["holdout_test"]["candidate_true_net"]=[-3,-2,-1]
        with self.assertRaises(ValueError): audit(data)
        data=payload(); data["suggested_rules"][0]["evidence_ids"]=["unknown"]
        with self.assertRaises(ValueError): audit(data)

if __name__ == "__main__": unittest.main()
