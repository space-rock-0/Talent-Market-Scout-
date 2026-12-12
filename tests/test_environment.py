from src.environment.simulator import AgentSimulator


def test_simulator_lifecycle():
    env = AgentSimulator(max_steps=2)
    obs = env.reset()
    assert obs["step"] == 0
    _, reward, done, _ = env.step("move_forward")
    assert reward == 1.0
    assert not done
