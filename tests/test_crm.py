import pandas as pd

from utils.crm import add_opportunity_outcome, classify_opportunity_status


def test_classifies_known_won_and_lost_statuses():
    assert classify_opportunity_status("Won") == "Won"
    assert classify_opportunity_status("Closed-Won") == "Won"
    assert classify_opportunity_status("Lost") == "Lost"
    assert classify_opportunity_status("Closed Lost") == "Lost"


def test_unclosed_custom_crm_stages_remain_open():
    assert classify_opportunity_status("Negotiation") == "Open"
    assert classify_opportunity_status("Proposal Sent") == "Open"
    assert classify_opportunity_status("New") == "Open"


def test_add_opportunity_outcome_does_not_mutate_input():
    source = pd.DataFrame({"status": ["Won", "Negotiation", "Lost"]})
    result = add_opportunity_outcome(source)

    assert result["opportunity_outcome"].tolist() == ["Won", "Open", "Lost"]
    assert "opportunity_outcome" not in source.columns


def test_target_metric_normalization_supports_business_labels():
    from utils.crm import normalize_target_metric

    assert normalize_target_metric("Follow-ups") == "followups"
    assert normalize_target_metric("Tasks Completed") == "tasks_completed"
    assert normalize_target_metric("Revenue") == "revenue"
