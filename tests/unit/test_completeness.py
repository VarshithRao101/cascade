from certcascade.concise.completeness import LexicalFactMatcher, check_facts, content_words


def test_content_words_drop_stopwords():
    assert content_words("The capital of Australia is Canberra.") == {"capital", "australia",
                                                                      "canberra"}


def test_full_answer_covers_all_facts():
    facts = ["Canberra is the capital", "chosen as a compromise between Sydney and Melbourne"]
    ans = ("Canberra is the capital of Australia; it was chosen as a compromise between "
           "Sydney and Melbourne.")
    c = check_facts(ans, facts)
    assert c.coverage == 1.0 and not c.omission


def test_short_answer_flags_omission():
    facts = ["Canberra is the capital", "chosen as a compromise between Sydney and Melbourne"]
    c = check_facts("Canberra.", facts, question="What is the capital of Australia, and why?")
    assert c.omission and c.missing == [facts[1]] and c.coverage == 0.5


def test_numbers_are_content():
    m, q = LexicalFactMatcher(), "What is the result?"
    assert m.present("the result is 3.14", "approximately 3.14", q)
    assert not m.present("the result is 3.14", "approximately 2.71", q)


def test_no_facts_means_complete():
    assert not check_facts("anything", []).omission
