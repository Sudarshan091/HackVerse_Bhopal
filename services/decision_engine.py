import json
from pathlib import Path

from schemas import AIAnalysis, Answer, Category, ClarificationOption, Decision, Hazard, Route

RULES = json.loads((Path(__file__).resolve().parents[1] / "data" / "waste_rules.json").read_text(encoding="utf-8"))
CONFIDENCE_MINIMUM = 0.60
LABELS = {
    Answer.WORKING: "Working without known damage",
    Answer.NOT_WORKING: "No longer works",
    Answer.ELECTRICAL_DAMAGE: "Exposed wires or burn marks",
    Answer.BATTERY_DAMAGE: "Damaged, swollen or leaking",
    Answer.BATTERY_INTACT: "Appears intact",
    Answer.CLEAN_DRY: "Clean and dry",
    Answer.SOILED: "Soiled or mixed with other waste",
    Answer.INTACT: "Intact and usable",
    Answer.BROKEN: "Broken or unusable",
    Answer.UNSURE: "Not sure",
}
REPORT_HAZARDS = {
    Answer.ELECTRICAL_DAMAGE: Hazard.ELECTRICAL_DAMAGE,
    Answer.BATTERY_DAMAGE: Hazard.BATTERY_DAMAGE,
}
CONDITION_QUESTIONS = {
    Category.E_WASTE: (
        "What do you already know about its condition?",
        (Answer.WORKING, Answer.NOT_WORKING, Answer.ELECTRICAL_DAMAGE),
    ),
    Category.BATTERY_WASTE: (
        "Have you already noticed signs of battery damage?",
        (Answer.BATTERY_INTACT, Answer.BATTERY_DAMAGE),
    ),
}
DRY_QUESTIONS = (
    ("Is it clean and dry?", (Answer.CLEAN_DRY, Answer.SOILED)),
    ("Is it intact and still usable?", (Answer.INTACT, Answer.BROKEN)),
)
STREAMS = {
    Category.DRY: (Route.REUSE, Route.REPAIR, Route.DONATE, Route.SELL, Route.RECYCLE, Route.RESIDUAL),
    Category.WET: (Route.COMPOST,),
    Category.SANITARY: (Route.RESIDUAL,),
    Category.SPECIAL_CARE: (Route.SPECIALIZED,),
    Category.OTHER: (Route.RESIDUAL,),
    Category.UNKNOWN: (Route.CONFIRM,),
}


def _clarification(analysis: AIAnalysis):
    if analysis.category in CONDITION_QUESTIONS:
        return CONDITION_QUESTIONS[analysis.category]
    if analysis.category == Category.DRY and analysis.needs_clarification:
        for question, options in DRY_QUESTIONS:
            if set(options).intersection(analysis.clarification_options):
                return question, options
        return DRY_QUESTIONS[1]
    return None, ()


def decide(analysis: AIAnalysis, answer: Answer | None = None) -> Decision:
    category = analysis.category
    hazards = list(dict.fromkeys(analysis.hazards))
    reported = REPORT_HAZARDS.get(answer)
    if reported is not None and reported not in hazards:
        hazards.append(reported)

    question = None
    options = ()
    reason = None
    override = None
    alternatives = []
    uncertainty = ""
    warnings = [RULES["hazards"][hazard]["warning"] for hazard in hazards]
    ceramic = category == Category.DRY and "ceramic" in " ".join([analysis.item_name, *analysis.materials]).lower()

    if hazards:
        route = Route.SPECIALIZED
        reason = "A potential hazard requires separate handling and case-specific instructions."
        override = "Unbin changed the suggested route because a potential hazard was flagged."
    elif not analysis.is_waste_item or analysis.confidence < CONFIDENCE_MINIMUM or category == Category.UNKNOWN:
        route = Route.SPECIALIZED if category in (Category.SPECIAL_CARE, Category.BATTERY_WASTE) else Route.CONFIRM
        uncertainty = "The photo did not establish the item’s identity well enough to rely on the initial suggestion."
        override = "Unbin changed the suggested route because identification was uncertain."
    elif (clarification := _clarification(analysis))[1] and answer is None:
        route = Route.CONFIRM
        question, options = clarification
        options = (*options, Answer.UNSURE)
        reason = "The best next step depends on the item's condition."
        override = "Unbin is asking about condition before recommending a recovery route."
    elif category == Category.E_WASTE:
        route = Route.REUSE if answer == Answer.WORKING else Route.SPECIALIZED
        if route == Route.REUSE:
            reason = "Your report of normal operation and no known damage supports keeping it in use."
            alternatives = [Route.SPECIALIZED]
        uncertainty = "A photo and a condition report cannot establish electrical safety."
        override = "Unbin selected the route using your condition report and its electronics handling rules."
    elif category == Category.BATTERY_WASTE:
        route = Route.SPECIALIZED
        uncertainty = "Appearance alone cannot establish a battery’s condition."
        override = "Unbin uses separate collection for discarded batteries."
    elif category == Category.DRY and answer in (Answer.SOILED, Answer.UNSURE, Answer.BROKEN):
        route = Route.CONFIRM
        reason = "Ask your waste collector about this material and its condition before choosing a stream."
        uncertainty = "Acceptance depends on the material, its condition and local collection instructions."
        override = "Unbin changed the suggested route based on your condition report."
    else:
        allowed = STREAMS[category]
        if ceramic:
            allowed = (Route.REUSE, Route.DONATE, Route.SELL, Route.RESIDUAL)
            uncertainty = "Ceramic items typically need different handling from glass bottles and jars."
        default = Route.RECYCLE if category == Category.DRY and not ceramic else allowed[-1]
        if answer == Answer.INTACT:
            default = Route.REUSE
        if answer == Answer.CLEAN_DRY:
            allowed = tuple(route for route in allowed if route in (Route.RECYCLE, Route.RESIDUAL))
        route = analysis.suggested_route if analysis.suggested_route in allowed else default
        alternatives = list(dict.fromkeys(r for r in analysis.alternatives if r in allowed and r != route))
        if ceramic and route == Route.RESIDUAL:
            reason = "Confirm how your collector accepts ceramics before discarding them."
        override = "Unbin changed the suggested route to match this waste stream and condition."

    guide = RULES["routes"][route]
    steps = list(guide["steps"])
    prohibited = list(guide["prohibited"])
    disposal = RULES["categories"][category]
    if hazards:
        steps = list(dict.fromkeys(step for hazard in hazards for step in RULES["hazards"][hazard]["steps"]))
        prohibited.extend(action for hazard in hazards for action in RULES["hazards"][hazard]["prohibited"])
        disposal = "Mixed waste can expose other people to this hazard during collection or sorting."
    elif category == Category.E_WASTE:
        prohibited.append("Do not power on the item to answer this question or use it if there are signs of damage.")
        if route == Route.SPECIALIZED:
            steps = ["Ask the manufacturer about take-back or contact an authorized e-waste handler."]
        elif route == Route.REUSE:
            steps = ["Use it only for its intended purpose and stop if you notice damage, overheating or faults.", "If its safety is uncertain, ask a qualified service provider to assess it first."]
    elif category == Category.BATTERY_WASTE:
        prohibited.append("Do not open, charge or handle a suspect battery to inspect it.")
        if route == Route.SPECIALIZED:
            steps = ["Ask the manufacturer or an authorized battery collector about their handover process."]
    elif category == Category.SANITARY and route == Route.RESIDUAL:
        reason = "Used sanitary items require separate, securely wrapped collection."
        steps = ["Follow local wrapping instructions and hand it over in the separate sanitary waste stream."]
        prohibited = ["Do not mix used sanitary items with dry recycling or compost."]
    elif ceramic and route == Route.RESIDUAL:
        prohibited.append("Keep ceramics out of the bottle and jar glass stream unless your collector accepts them.")

    if question:
        steps = ["Choose the answer that matches what you already know about the item."]
    return Decision(
        route=route,
        reason=reason or guide["reason"],
        alternatives=alternatives,
        steps=steps,
        prohibited_actions=prohibited,
        warnings=warnings,
        hazards=hazards,
        uncertainty=uncertainty or "Materials and condition are inferred from the photo. Local collection acceptance varies.",
        disposal_note=disposal,
        clarification_question=question,
        clarification_options=[ClarificationOption(id=option, label=LABELS[option]) for option in options],
        clarification_answer=answer,
        override_reason=override if route != analysis.suggested_route else None,
        can_complete=route != Route.CONFIRM and (analysis.is_waste_item or bool(hazards)),
    )


def explain_recovery(analysis: AIAnalysis, decision: Decision) -> dict:
    """Describe a finished decision without reevaluating it or exposing model instructions."""
    changed = decision.override_reason is not None and decision.route != analysis.suggested_route
    approved = {decision.route, *decision.alternatives}
    rejected = (
        analysis.suggested_route
        if changed and decision.route != Route.CONFIRM and analysis.suggested_route not in {*approved, Route.CONFIRM}
        else None
    )
    ruled_out = [rejected] if rejected is not None else []
    safety_rule = None
    if decision.hazards and decision.route == Route.SPECIALIZED:
        ruled_out.extend((Route.REUSE, Route.REPAIR, Route.DONATE, Route.SELL, Route.RECYCLE))
        if changed:
            safety_rule = "A flagged hazard triggers specialized collection and rules out ordinary recovery routes."
    elif rejected is not None and (
        (decision.route == Route.SPECIALIZED and analysis.category in (
            Category.BATTERY_WASTE, Category.E_WASTE, Category.SPECIAL_CARE,
        ))
        or (decision.route == Route.RESIDUAL and analysis.category == Category.SANITARY)
    ):
        safety_rule = decision.disposal_note

    return {
        "ruled_out_routes": list(dict.fromkeys(route for route in ruled_out if route not in approved)),
        "reported_condition": LABELS.get(decision.clarification_answer),
        "safety_override": {"rule": safety_rule, "rejected_route": rejected} if safety_rule else None,
    }
