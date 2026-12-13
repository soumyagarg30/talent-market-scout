import argparse
import json

from langgraph.types import Command

from src.config import CURRENCY
from src.graph import build, missing, start
from src.nodes.report import markdown
from src.schemas import HiringRequest, SearchPlan


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("role")
    parser.add_argument("location")
    for key in ("seniority", "work_mode", "currency"):
        parser.add_argument("--" + key, default="")
    args = vars(parser.parse_args())
    if missing():
        parser.error("Set " + ", ".join(missing()) + " in .env")
    graph = build()
    state, cfg = start(HiringRequest(**args))
    result = graph.invoke(state, cfg)
    while result.get("__interrupt__"):
        event = result["__interrupt__"][0].value
        if "questions" in event:
            answers = [input(q + " ") for q in event["questions"]]
        else:
            print(json.dumps(event["plan"], indent=2))
            while True:
                raw = input("Enter to approve or paste edited JSON: ")
                if not raw and event["plan"]["country_code"] in CURRENCY:
                    answers = "approve"
                    break
                try:
                    plan = SearchPlan.model_validate_json(raw)
                    if plan.country_code in CURRENCY:
                        answers = plan.model_dump()
                        break
                except ValueError:
                    pass
                print("Invalid plan or unsupported market")
        result = graph.invoke(Command(resume=answers), cfg)
    print(markdown(result["brief"]))
    print("outputs/" + state["run_id"], result.get("errors", []))


if __name__ == "__main__":
    main()
