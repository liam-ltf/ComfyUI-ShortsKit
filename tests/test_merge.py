from shortskit.captions.words import Word, merge_tokens, should_merge


def W(text, start, end=None):
    return Word(text=text, start=start, end=end if end is not None else start + 0.2)


def test_should_merge_number_with_thousands_separator():
    assert should_merge("1", ",400")
    assert should_merge("12", ",000")


def test_should_merge_hyphenated_fragment():
    assert should_merge("scale", "-up")
    assert should_merge("right", "-sizing")


def test_should_merge_contraction():
    assert should_merge("don", "'t")
    assert should_merge("James", "'s")


def test_should_not_merge_normal_words():
    assert not should_merge("cluster.", "Payments")
    assert not should_merge("every", "team")
    assert not should_merge("1", "clusters")


def test_merge_tokens_joins_whisper_splits():
    words = merge_tokens(
        [
            W("Salesforce", 0.0),
            W("with", 0.3),
            W("1", 0.5, 0.7),
            W(",400", 0.7, 1.1),
            W("clusters", 1.1, 1.4),
            W("scale", 2.0, 2.2),
            W("-up", 2.2, 2.4),
        ]
    )
    texts = [w.text for w in words]
    assert "1,400" in texts
    assert "scale-up" in texts
    assert ",400" not in texts
    one = next(w for w in words if w.text == "1,400")
    assert one.start == 0.5
    assert one.end == 1.1


def test_dollar_plus_digits():
    words = merge_tokens([W("$", 0.0, 0.1), W("5", 0.1, 0.3), W("million", 0.3, 0.6)])
    assert [w.text for w in words] == ["$5", "million"]
