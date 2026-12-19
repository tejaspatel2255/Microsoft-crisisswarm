from core.scenario import load_demo_scenario
from core.swarm import run_swarm

if __name__ == "__main__":
    out = run_swarm(load_demo_scenario())
    print("mode:", out.get("mode"))
