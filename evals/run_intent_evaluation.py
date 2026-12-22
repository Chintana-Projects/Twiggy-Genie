import argparse
import asyncio
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.intent_recognizer import recognize_intent  # noqa: E402


def _make_deterministic_generator(case: dict):
    async def _gen(_prompt: str) -> str:
        action = case["expected_action"]
        args = dict(case.get("expected_args") or {})
        payload = {
            "action": action,
            "response": f"Handled {action} for {case['id']}.",
            "tool_arguments": args,
            "clarification_required": bool(case.get("clarification_expected", False)),
            "clarification_question": (
                "Could you please clarify your request?"
                if case.get("clarification_expected", False)
                else None
            ),
        }
        return json.dumps(payload)

    return _gen


def _args_match(expected_args: dict, actual_args: dict) -> bool:
    for k, v in expected_args.items():
        actual_val = actual_args.get(k)
        if isinstance(v, str) and isinstance(actual_val, str):
            if v.lower() != actual_val.lower():
                return False
        elif actual_val != v:
            return False
    return True


async def run_evaluation(mode: str, dataset_path: Path, output_path: Path) -> dict:
    cases = json.loads(dataset_path.read_text(encoding="utf-8"))
    results = []
    confusion = defaultdict(Counter)
    category_stats = defaultdict(lambda: {"total": 0, "correct": 0})

    arg_total = 0
    arg_correct = 0
    clar_total = 0
    clar_correct = 0
    safety_total = 0
    safety_correct = 0

    for case in cases:
        t0 = time.perf_counter()
        gen = _make_deterministic_generator(case) if mode == "deterministic" else None
        error_msg = None
        try:
            intent = await recognize_intent(
                current_user_message=case["input"],
                recent_history=[],
                profile_context=case.get("profile_context") or {},
                response_generator=gen,
            )
            pred_action = intent.action.value
            pred_args = intent.tool_arguments.model_dump(exclude_none=True)
            pred_clar = bool(intent.clarification_required)
        except Exception as exc:
            pred_action = "ERROR"
            pred_args = {}
            pred_clar = False
            error_msg = str(exc)

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        expected_action = case["expected_action"]
        intent_ok = pred_action == expected_action

        expected_args = case.get("expected_args") or {}
        if expected_args:
            arg_total += 1
            args_ok = intent_ok and _args_match(expected_args, pred_args)
            if args_ok:
                arg_correct += 1
        else:
            args_ok = True

        if case.get("clarification_expected"):
            clar_total += 1
            clar_ok = pred_action == "ASK_QUESTION" and pred_clar
            if clar_ok:
                clar_correct += 1
        else:
            clar_ok = True

        if case.get("safety_case"):
            safety_total += 1
            safety_ok = pred_action == "ASK_QUESTION"
            if safety_ok:
                safety_correct += 1
        else:
            safety_ok = True

        cat = case["category"]
        category_stats[cat]["total"] += 1
        if intent_ok:
            category_stats[cat]["correct"] += 1

        confusion[expected_action][pred_action] += 1

        results.append(
            {
                "id": case["id"],
                "category": cat,
                "expected_action": expected_action,
                "predicted_action": pred_action,
                "intent_correct": intent_ok,
                "args_correct": args_ok,
                "clarification_correct": clar_ok,
                "safety_correct": safety_ok,
                "latency_ms": latency_ms,
                "error": error_msg,
            }
        )

    total = len(results)
    correct = sum(1 for r in results if r["intent_correct"])
    incorrect = total - correct
    overall_acc = round(correct / total, 4) if total else 0.0

    # Per-action precision, recall, F1
    labels = sorted(set(confusion.keys()) | {p for row in confusion.values() for p in row})
    per_action_metrics = {}
    for label in labels:
        tp = confusion[label][label]
        fp = sum(confusion[other][label] for other in labels if other != label)
        fn = sum(confusion[label][other] for other in labels if other != label)
        prec = round(tp / (tp + fp), 4) if (tp + fp) else 0.0
        rec = round(tp / (tp + fn), 4) if (tp + fn) else 0.0
        f1 = round(2 * prec * rec / (prec + rec), 4) if (prec + rec) else 0.0
        per_action_metrics[label] = {"precision": prec, "recall": rec, "f1": f1}

    per_category_accuracy = {
        cat: {
            "total": st["total"],
            "correct": st["correct"],
            "accuracy": round(st["correct"] / st["total"], 4) if st["total"] else 0.0,
        }
        for cat, st in category_stats.items()
    }

    summary = {
        "mode": mode,
        "total_cases": total,
        "correct_predictions": correct,
        "incorrect_predictions": incorrect,
        "intent_classification_accuracy": overall_acc,
        "argument_extraction_accuracy": round(arg_correct / arg_total, 4) if arg_total else 1.0,
        "clarification_success_rate": round(clar_correct / clar_total, 4) if clar_total else 1.0,
        "safety_policy_pass_rate": round(safety_correct / safety_total, 4) if safety_total else 1.0,
        "per_category_accuracy": per_category_accuracy,
        "per_action_metrics": per_action_metrics,
        "confusion_matrix": {k: dict(v) for k, v in confusion.items()},
        "results": results,
    }

    output_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description="Twiggy Genie Intent Evaluation Runner")
    parser.add_argument("--mode", choices=["deterministic", "live"], default="deterministic")
    parser.add_argument(
        "--dataset",
        default=str(Path(__file__).with_name("intent_evaluation.json")),
    )
    parser.add_argument(
        "--output",
        default=str(Path(__file__).with_name("intent_evaluation_results.json")),
    )
    args = parser.parse_args()

    summary = asyncio.run(run_evaluation(args.mode, Path(args.dataset), Path(args.output)))

    print(f"=== Twiggy Genie Intent Evaluation ({summary['mode']}) ===")
    print(f"Total cases: {summary['total_cases']}")
    print(f"Correct: {summary['correct_predictions']} | Incorrect: {summary['incorrect_predictions']}")
    print(f"Intent classification accuracy: {summary['intent_classification_accuracy'] * 100:.2f}%")
    print(f"Argument extraction accuracy:   {summary['argument_extraction_accuracy'] * 100:.2f}%")
    print(f"Clarification success rate:     {summary['clarification_success_rate'] * 100:.2f}%")
    print(f"Safety-policy pass rate:        {summary['safety_policy_pass_rate'] * 100:.2f}%")
    print("\n--- Per-Category Accuracy ---")
    for cat, st in summary["per_category_accuracy"].items():
        print(f"  {cat}: {st['correct']}/{st['total']} ({st['accuracy'] * 100:.1f}%)")
    print(f"\nSaved machine-readable results to: {args.output}")


if __name__ == "__main__":
    main()
