#!/usr/bin/env python3
"""A small executable target for explicit Fidelity bounded-store declarations.

This interpreter implements one declared contract: a bounded integer store
with named add/subtract operations. It does not evaluate source text or run
model-generated Python. The declarations are assumptions, not physical proof.
"""
from __future__ import annotations

import re
from typing import Any, Optional

SOURCE_SCHEMA = "fidelity-bounded-store-source-v1"
SPEC_SCHEMA = "fidelity-bounded-store-v1"
PLAN_SCHEMA = "fidelity-bounded-store-plan-v1"
EXECUTION_SCHEMA = "fidelity-bounded-store-execution-v1"
VERIFICATION_SCHEMA = "fidelity-bounded-store-verification-v1"
MAX_ABS_BOUND = 1_000_000_000_000
MAX_OPERATIONS = 16
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,50}\Z")


class RuntimeContractError(ValueError):
    """A bounded-store declaration or request is invalid."""


def _name(value: Any, field: str) -> str:
    if not isinstance(value, str) or not NAME.fullmatch(value):
        raise RuntimeContractError(f"{field} must be a simple identifier.")
    return value


def _bounds(minimum: Any, maximum: Any) -> tuple[int, int]:
    if (type(minimum) is not int or type(maximum) is not int or
            not -MAX_ABS_BOUND <= minimum <= maximum <= MAX_ABS_BOUND):
        raise RuntimeContractError("Runtime bounds must be ordered integers within the supported range.")
    return minimum, maximum


def _operations(value: Any, *, plan: bool) -> list[dict[str, str]]:
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_OPERATIONS:
        raise RuntimeContractError(f"Runtime requires 1–{MAX_OPERATIONS} operations.")
    result: list[dict[str, str]] = []
    seen: set[str] = set()
    allowed = {"name", "effect", "amount_input"} if plan else {"name", "effect"}
    for item in value:
        if not isinstance(item, dict) or set(item) != allowed:
            raise RuntimeContractError("Runtime operation has unsupported or missing fields.")
        name = _name(item["name"], "Operation name")
        if name in seen or item["effect"] not in ("add", "subtract"):
            raise RuntimeContractError("Runtime operation names must be unique and effects must be add or subtract.")
        seen.add(name)
        output = {"name": name, "effect": item["effect"]}
        if plan:
            output["amount_input"] = _name(item["amount_input"], "Amount input")
        result.append(output)
    return result


def card_from_source(source: Any) -> dict[str, Any]:
    """Reduce the explicit bounded-store source schema to an invariant card.

    All supported fields are mapped, and unknown fields are rejected rather than
    ignored. The fixed schema, not an interpretation of prose, defines the
    integer, nonnegative-amount, and fail-closed transition semantics.
    """
    fields = {"schema", "title", "noun_verb", "purpose", "falsifiable_test", "state", "operations"}
    if not isinstance(source, dict) or set(source) != fields or source.get("schema") != SOURCE_SCHEMA:
        raise RuntimeContractError("Unsupported bounded-store source or source fields.")
    state = source["state"]
    if not isinstance(state, dict) or set(state) != {"name", "unit", "minimum", "maximum"}:
        raise RuntimeContractError("Bounded-store state must declare name, unit, minimum and maximum.")
    name = _name(state["name"], "State name")
    minimum, maximum = _bounds(state["minimum"], state["maximum"])
    unit = state["unit"]
    if unit is not None and (not isinstance(unit, str) or not unit.strip() or len(unit) > 100 or
                             any(ord(char) < 32 for char in unit)):
        raise RuntimeContractError("Source unit must be text or null.")
    operations = _operations(source["operations"], plan=True)
    if any(item["amount_input"] == name for item in operations):
        raise RuntimeContractError("An amount input must be distinct from the state.")
    runtime = {"schema": SPEC_SCHEMA, "state": name, "minimum": minimum, "maximum": maximum,
               "operations": [{"name": item["name"], "effect": item["effect"]} for item in operations]}
    operators = [{"name": item["name"], "inputs": [name, item["amount_input"]], "outputs": [name]}
                 for item in operations]
    bound = f"{minimum} <= {name} <= {maximum}" + (f" {unit}" if unit is not None else "")
    return {
        "schema": "fidelity-invariant-card-v1",
        "purpose": source["purpose"], "falsifiable_test": source["falsifiable_test"],
        "elements": [{"title": source["title"], "noun_verb": source["noun_verb"],
                      "state": [{"name": name, "unit": unit, "range": f"{minimum} to {maximum}"}],
                      "numbers": [{"value": minimum, "unit": unit}, {"value": maximum, "unit": unit}],
                      "operators": operators,
                      "invariants": [{"statement": bound, "why": "bound stored state"},
                                     {"statement": "Amounts are nonnegative integers; invalid transitions are rejected.",
                                      "why": "reject invalid transitions"}],
                      "runtime": runtime}],
    }


def validate_spec(spec: Any, card: dict[str, Any]) -> dict[str, Any]:
    """Validate the runtime declaration and its links to the authored R2 card."""
    if (not isinstance(spec, dict) or set(spec) != {"schema", "state", "minimum", "maximum", "operations"} or
            spec.get("schema") != SPEC_SCHEMA):
        raise RuntimeContractError("Unsupported bounded-store declaration.")
    state = _name(spec["state"], "State name")
    minimum, maximum = _bounds(spec["minimum"], spec["maximum"])
    operations = _operations(spec["operations"], plan=False)
    states = [item for item in card.get("state", []) if item.get("name") == state]
    if len(states) != 1 or states[0].get("range") != f"{minimum} to {maximum}":
        raise RuntimeContractError("Runtime bounds must match the declared state range as 'minimum to maximum'.")
    for operation in operations:
        declared = [item for item in card.get("operators", []) if item.get("name") == operation["name"]]
        if len(declared) != 1:
            raise RuntimeContractError("Every runtime operation needs one matching declared interface.")
        inputs, outputs = declared[0].get("inputs"), declared[0].get("outputs")
        if (not isinstance(inputs, list) or len(inputs) != 2 or inputs.count(state) != 1 or outputs != [state]):
            raise RuntimeContractError("Runtime interfaces need the state and one amount as inputs, and the state as output.")
        amount_input = next(value for value in inputs if value != state)
        _name(amount_input, "Amount input")
    return {"schema": SPEC_SCHEMA, "state": state, "minimum": minimum, "maximum": maximum,
            "operations": operations}


def build_plan(spec: Any, card: dict[str, Any]) -> dict[str, Any]:
    clean = validate_spec(spec, card)
    state = clean["state"]
    unit = next(item["unit"] for item in card["state"] if item["name"] == state)
    operations = []
    for operation in clean["operations"]:
        declared = next(item for item in card["operators"] if item["name"] == operation["name"])
        amount = next(value for value in declared["inputs"] if value != state)
        operations.append({**operation, "amount_input": amount})
    return validate_plan({"schema": PLAN_SCHEMA, "state": state, "unit": unit,
                          "minimum": clean["minimum"], "maximum": clean["maximum"],
                          "operations": operations, "out_of_bounds": "reject"})


def validate_plan(plan: Any) -> dict[str, Any]:
    """Revalidate a regrown plan, even if its checksum has been recomputed."""
    fields = {"schema", "state", "unit", "minimum", "maximum", "operations", "out_of_bounds"}
    if (not isinstance(plan, dict) or set(plan) != fields or plan.get("schema") != PLAN_SCHEMA or
            plan.get("out_of_bounds") != "reject"):
        raise RuntimeContractError("Unsupported bounded-store execution plan.")
    state = _name(plan["state"], "State name")
    minimum, maximum = _bounds(plan["minimum"], plan["maximum"])
    unit: Optional[str] = plan["unit"]
    if unit is not None and (not isinstance(unit, str) or not unit.strip() or len(unit) > 100):
        raise RuntimeContractError("Runtime unit must be text or null.")
    operations = _operations(plan["operations"], plan=True)
    if any(op["amount_input"] == state for op in operations):
        raise RuntimeContractError("An amount input must be distinct from the state.")
    return {"schema": PLAN_SCHEMA, "state": state, "unit": unit, "minimum": minimum, "maximum": maximum,
            "operations": operations, "out_of_bounds": "reject"}


def execute_plan(plan: Any, operation: Any, value: Any, amount: Any) -> dict[str, Any]:
    """Execute one transition without eval, arbitrary code, or persistent state."""
    clean = validate_plan(plan)
    name = _name(operation, "Operation name")
    selected = next((item for item in clean["operations"] if item["name"] == name), None)
    if selected is None:
        raise RuntimeContractError("Unknown runtime operation.")
    if type(value) is not int or not clean["minimum"] <= value <= clean["maximum"]:
        raise RuntimeContractError("Initial state is not an integer within the declared bounds.")
    if type(amount) is not int or amount < 0:
        raise RuntimeContractError("Amount must be a nonnegative integer.")
    if selected["effect"] == "add":
        if amount > clean["maximum"] - value:
            raise RuntimeContractError("Transition exceeds the declared bounds; state was not changed.")
        after = value + amount
    else:
        if amount > value - clean["minimum"]:
            raise RuntimeContractError("Transition exceeds the declared bounds; state was not changed.")
        after = value - amount
    return {"schema": EXECUTION_SCHEMA, "state": clean["state"], "unit": clean["unit"],
            "operation": name, "amount": amount, "before": value, "after": after, "status": "accepted"}


def verify_plan(plan: Any) -> dict[str, Any]:
    """Run deterministic boundary probes against the actual interpreter."""
    clean = validate_plan(plan)
    low, high = clean["minimum"], clean["maximum"]
    width = high - low
    cases: list[dict[str, Any]] = []

    def check(label: str, operation: str, value: Any, amount: Any, expected: Any) -> None:
        try:
            observed: Any = execute_plan(clean, operation, value, amount)["after"]
        except RuntimeContractError:
            observed = "rejected"
        cases.append({"name": label, "operation": operation, "value": value, "amount": amount,
                      "expected": expected, "observed": observed, "passed": observed == expected})

    for operation in clean["operations"]:
        name, effect = operation["name"], operation["effect"]
        check("zero at minimum", name, low, 0, low)
        check("zero at maximum", name, high, 0, high)
        if effect == "add":
            check("one from minimum", name, low, 1, low + 1 if width else "rejected")
            check("overflow at maximum", name, high, 1, "rejected")
            check("traverse full range", name, low, width, high)
        else:
            check("one from maximum", name, high, 1, high - 1 if width else "rejected")
            check("underflow at minimum", name, low, 1, "rejected")
            check("traverse full range", name, high, width, low)
        check("negative amount", name, low, -1, "rejected")
        check("boolean amount", name, low, True, "rejected")
        check("below minimum", name, low - 1, 0, "rejected")
        check("above maximum", name, high + 1, 0, "rejected")
        check("boolean state", name, True, 0, "rejected")
    # A name not in the plan, chosen without assuming any particular operation.
    unknown = "unknown"
    while any(item["name"] == unknown for item in clean["operations"]):
        unknown += "_"
    check("unknown operation", unknown, low, 0, "rejected")
    passed = sum(case["passed"] for case in cases)
    return {"schema": VERIFICATION_SCHEMA, "state": clean["state"], "test_count": len(cases),
            "passed": passed, "failed": len(cases) - passed, "cases": cases,
            "scope": "Checks this bounded-integer interpreter, not physical behavior or all prose invariants."}
