"""Print validated operator configuration for Compose; no services are started."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from jarvis.models.profiles import load_profile

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", required=True)
    args = parser.parse_args()
    profile = load_profile(args.profile)
    print(f"JARVIS_MODEL_PROFILE={profile.id}")
    print(f"JARVIS_RUNTIME_MEMORY_MIB={profile.deployment_memory_mib}")
