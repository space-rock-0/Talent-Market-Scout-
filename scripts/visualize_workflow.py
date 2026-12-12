from src.utils.visualizer import render_ascii_workflow

if __name__ == "__main__":
    sample_plan = [
        {"step": 1, "tool": "web_search"},
        {"step": 2, "tool": "summarize"},
    ]
    print(render_ascii_workflow(sample_plan))
