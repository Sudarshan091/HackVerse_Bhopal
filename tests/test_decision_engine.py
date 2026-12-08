import pytest

from schemas import Answer, Hazard, Route
from services.decision_engine import decide


def test_recyclable_dry_cardboard(analysis_factory):
    decision = decide(analysis_factory())
    assert decision.route == Route.RECYCLE
    assert decision.alternatives == [Route.REUSE]
    assert decision.can_complete
    assert not decision.warnings


def test_organic_waste_uses_compost_stream(analysis_factory):
    decision = decide(analysis_factory(item_name="Banana peel", category="wet"))
    assert decision.route == Route.COMPOST
    assert decision.override_reason
    assert not decision.alternatives
    assert "wet-waste collector" in " ".join(decision.steps)


def test_unknown_electronic_condition_requires_confirmation(analysis_factory):
    analysis = analysis_factory(category="e_waste", suggested_route="reuse")
    first = decide(analysis)
    assert first.route == Route.CONFIRM
    assert not first.can_complete
    assert Answer.ELECTRICAL_DAMAGE in {option.id for option in first.clarification_options}
    assert "Do not power on" in " ".join(first.prohibited_actions)
    uncertain = decide(analysis, Answer.UNSURE)
    assert uncertain.route == Route.SPECIALIZED
    assert not uncertain.alternatives
    working = decide(analysis, Answer.WORKING)
    assert working.route == Route.REUSE
    assert "cannot establish electrical safety" in working.uncertainty


@pytest.mark.parametrize(
    ("hazard", "category", "hint"),
    [
        (Hazard.BATTERY_DAMAGE, "battery_waste", "Do not charge"),
        (Hazard.ELECTRICAL_DAMAGE, "e_waste", "Do not touch exposed wires"),
        (Hazard.CHEMICAL, "special_care", "Do not mix"),
        (Hazard.SHARPS, "dry", "bare hands"),
    ],
)
def test_hazard_override_removes_unsafe_routes_and_steps(analysis_factory, hazard, category, hint):
    analysis = analysis_factory(
        category=category,
        hazards=[hazard],
        suggested_route="repair",
        alternatives=["reuse", "sell", "donate", "recycle"],
        recommended_steps=["Open it and burn the contents."],
        prohibited_actions=["Keep it away from the authorized collector."],
    )
    decision = decide(analysis)
    assert decision.route == Route.SPECIALIZED
    assert decision.override_reason
    assert not decision.alternatives
    assert hazard in decision.hazards
    assert hint in " ".join(decision.prohibited_actions)
    assert analysis.recommended_steps[0] not in decision.steps
    assert analysis.prohibited_actions[0] not in decision.prohibited_actions
    assert decision.warnings


def test_clarification_cannot_bypass_existing_hazard(analysis_factory):
    first = analysis_factory(category="e_waste", hazards=[Hazard.ELECTRICAL_DAMAGE], needs_clarification=True)
    decision = decide(first, Answer.WORKING)
    assert decision.hazards == [Hazard.ELECTRICAL_DAMAGE]
    assert decision.route == Route.SPECIALIZED
    assert not decision.clarification_options


def test_self_reported_battery_damage_is_a_hazard(analysis_factory):
    analysis = analysis_factory(category="battery_waste", suggested_route="reuse")
    decision = decide(analysis, Answer.BATTERY_DAMAGE)
    assert decision.route == Route.SPECIALIZED
    assert decision.hazards == [Hazard.BATTERY_DAMAGE]
    assert not decision.alternatives


def test_low_confidence_disallows_reuse(analysis_factory):
    decision = decide(analysis_factory(confidence=0.35, suggested_route="reuse"))
    assert decision.route == Route.CONFIRM
    assert not decision.can_complete


def test_ceramics_kept_out_of_bottle_glass_recycling(analysis_factory):
    decision = decide(analysis_factory(item_name="Mug", materials=["Ceramic"], alternatives=["recycle"]))
    assert decision.route == Route.RESIDUAL
    assert Route.RECYCLE not in decision.alternatives
    assert any("bottle and jar glass" in step for step in decision.prohibited_actions)


@pytest.mark.parametrize(("category", "route"), [("special_care", Route.SPECIALIZED), ("sanitary", Route.RESIDUAL)])
def test_household_special_streams_reject_dry_recycling(analysis_factory, category, route):
    decision = decide(analysis_factory(category=category))
    assert decision.route == route
    assert Route.RECYCLE not in decision.alternatives
