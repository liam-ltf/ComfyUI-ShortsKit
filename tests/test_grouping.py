from shortskit.captions.words import Word, group_words, merge_tokens


def W(text, start, end):
    return Word(text=text, start=start, end=end)


def texts(groups):
    return [" ".join(w.text for w in g) for g in groups]


def test_breaks_on_sentence_punctuation():
    words = [
        W("Payments", 0.0, 0.2),
        W("gets", 0.2, 0.4),
        W("one.", 0.4, 0.7),
        W("Search", 0.7, 0.9),
        W("gets", 0.9, 1.1),
        W("one.", 1.1, 1.3),
    ]
    groups = group_words(words, min_words=2, max_words=4, max_chars=22, pause_gap=0.35)
    assert texts(groups) == ["Payments gets one.", "Search gets one."]


def test_breaks_on_pause_over_threshold():
    words = [
        W("Hello", 0.0, 0.3),
        W("there.", 0.3, 0.6),
        W("Later", 1.2, 1.4),  # 0.6 s gap
        W("on.", 1.4, 1.6),
    ]
    groups = group_words(words, pause_gap=0.35)
    assert texts(groups) == ["Hello there.", "Later on."]


def test_does_not_break_on_short_gap():
    words = [
        W("Hello", 0.0, 0.2),
        W("there", 0.25, 0.5),
        W("friend", 0.55, 0.8),
    ]
    groups = group_words(words, max_words=4, pause_gap=0.35)
    assert texts(groups) == ["Hello there friend"]


def test_max_words_and_max_chars():
    words = [
        W("Picture", 0.0, 0.3),
        W("a", 0.3, 0.4),
        W("scale-up", 0.4, 0.7),
        W("where", 0.7, 0.9),
        W("every", 0.9, 1.1),
        W("team", 1.1, 1.3),
        W("gets", 1.3, 1.5),
    ]
    groups = group_words(words, max_words=4, max_chars=22, pause_gap=0.35)
    lines = texts(groups)
    assert lines[0] == "Picture a scale-up"
    assert all(len(g) <= 4 for g in groups)
    # "Picture a scale-up where" is 24 chars, so 'where' starts the next line.
    assert lines[1].startswith("where")


def test_avoids_single_word_orphan_at_end_of_clause():
    words = [
        W("its", 0.0, 0.2),
        W("own", 0.2, 0.4),
        W("Kubernetes", 0.4, 0.8),
        W("cluster.", 0.8, 1.1),
    ]
    groups = group_words(words, max_words=4, max_chars=22, pause_gap=0.35)
    assert texts(groups) == ["its own Kubernetes cluster."]


def test_s02_like_script_groups_naturally():
    raw = [
        W("Picture", 0.0, 0.32),
        W("a", 0.32, 0.48),
        W("scale", 0.48, 0.68),
        W("-up", 0.68, 0.86),
        W("where", 0.86, 1.0),
        W("every", 1.0, 1.28),
        W("team", 1.28, 1.52),
        W("gets", 1.52, 1.72),
        W("its", 1.72, 1.88),
        W("own", 1.88, 2.12),
        W("Kubernetes", 2.12, 2.64),
        W("cluster.", 2.64, 2.98),
        W("Payments", 3.8, 3.94),
        W("gets", 3.94, 4.18),
        W("one.", 4.18, 4.48),
        W("Search", 5.1, 5.14),
        W("gets", 5.14, 5.4),
        W("one.", 5.4, 5.68),
        W("Even", 6.14, 6.26),
        W("the", 6.26, 6.42),
        W("intern", 6.42, 6.7),
        W("project", 6.7, 7.0),
        W("gets", 7.0, 7.24),
        W("one.", 7.24, 7.48),
    ]
    words = merge_tokens(raw)
    groups = group_words(words, max_words=4, max_chars=22, pause_gap=0.35)
    lines = texts(groups)
    assert "scale-up" in lines[0]
    assert any(line == "Payments gets one." for line in lines)
    assert any(line == "Search gets one." for line in lines)
    assert lines[-1].endswith("one.")
    assert all(1 <= len(g) <= 4 for g in groups)
