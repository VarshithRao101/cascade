from certcascade.concise.length_policy import CLASSES, MAX_TOKENS, longer, shift
from certcascade.concise.style import SHARED_PREPROMPT, system_prompt
from certcascade.evalkit.datasets import Item
from certcascade.evalkit.prompts import TEMPLATE_HASH, build_messages, template_hash


def test_shift_and_longer_clamp():
    assert shift("L1", 1) == "L2" and shift("L3", 2) == "L3" and shift("L0", -1) == "L0"
    assert longer("L0", "L2") == "L2"
    assert all(MAX_TOKENS[a] < MAX_TOKENS[b] for a, b in zip(CLASSES, CLASSES[1:], strict=False))


def test_system_prompt_profiles():
    assert system_prompt(False) == SHARED_PREPROMPT
    assert "single line" in system_prompt(False, "L0")
    assert "detailed" in system_prompt(True, "L0").lower()  # user override wins


def test_template_hashes_separate_lengths():
    hashes = {template_hash(c) for c in CLASSES}
    assert len(hashes) == 4 and TEMPLATE_HASH not in hashes
    assert template_hash(None) == TEMPLATE_HASH
    it = Item(id="x", dataset="gsm8k", task_type="math", grading="numeric", question="q",
              answer="1")
    assert "single line" in build_messages(it, "L0")[0].content
    assert "single line" not in build_messages(it)[0].content
