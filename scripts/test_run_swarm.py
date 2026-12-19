from core.scenario import load_florida_scenario
from core.swarm import run_swarm

if __name__ == "__main__":
    out = run_swarm(load_florida_scenario())
    print("mode:", out.get("mode"))
