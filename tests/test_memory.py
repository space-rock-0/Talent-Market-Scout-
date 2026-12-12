from src.memory.base_memory import BaseMemory
from src.memory.checkpointer import StateCheckpointer
from src.memory.conversation_memory import ConversationMemory
from src.memory.long_term import LongTermMemory
from src.memory.short_term import ShortTermMemory
from src.memory.summarizer import MemorySummarizer


def test_base_memory_contract_is_implemented_by_memory_classes(sample_query):
    memory = ShortTermMemory()
    assert isinstance(memory, BaseMemory)
    memory.add("query", sample_query)
    assert memory.retrieve(sample_query) == [{"key": "query", "value": sample_query}]


def test_short_term_memory_keeps_sliding_window():
    memory = ShortTermMemory(max_items=2)
    memory.add("one", 1)
    memory.add("two", 2)
    memory.add("three", 3)
    assert memory.retrieve("unused") == [
        {"key": "two", "value": 2},
        {"key": "three", "value": 3},
    ]


def test_long_term_memory_matches_then_falls_back():
    memory = LongTermMemory()
    memory.add("topic", "agent architecture")
    memory.add("other", "testing")
    assert memory.retrieve("architecture") == [
        {"key": "topic", "value": "agent architecture"}
    ]
    assert len(memory.retrieve("missing", top_k=1)) == 1


def test_conversation_memory_records_turns():
    memory = ConversationMemory()
    memory.append("user", "Hello")
    memory.append("assistant", "Hi")
    assert memory.get_history() == [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi"},
    ]


def test_memory_summarizer_handles_empty_and_content():
    summarizer = MemorySummarizer()
    assert summarizer.summarize_turns([]) == ""
    assert summarizer.summarize_turns([{"role": "user", "content": "Hello"}]) == (
        "Summary of 1 turns: user: Hello"
    )


def test_state_checkpointer_round_trip(tmp_path):
    checkpointer = StateCheckpointer(str(tmp_path))
    state = {"step": 2, "result": "complete"}
    checkpointer.save("run-1", state)
    assert checkpointer.load("run-1") == state
    assert checkpointer.load("missing") == {}
