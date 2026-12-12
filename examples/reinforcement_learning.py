from src.environment.simulator import AgentSimulator

if __name__ == "__main__":
    env = AgentSimulator(max_steps=3)
    env.reset()
    for step in range(3):
        obs, reward, done, _ = env.step(f"action_{step}")
        print(obs, "Reward:", reward, "Done:", done)
