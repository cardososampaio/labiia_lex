from __future__ import annotations

import pytest

from src.core.stopword_policy import is_noise_token, is_stopword_like, is_visual_content_term


@pytest.mark.parametrize("token", ["ii", "iii", "iv", "xii", "br", "org", "www", "a7", "c3", "a3o", "1o", "2o"])
def test_noise_tokens_are_ignored_like_stopwords(token):
    assert is_noise_token(token)
    assert is_stopword_like(token)
    assert not is_visual_content_term(token)


@pytest.mark.parametrize("token", ["dados", "civil", "vida", "mil", "ensino", "2023", "ética"])
def test_real_words_and_plain_numbers_are_not_noise(token):
    assert not is_noise_token(token)
