from pathlib import Path

from src.core.corpus_builder import CorpusBuilder


def test_builder_reuses_iramuteq_parser_without_tk_window() -> None:
    text = "**** *doc_1 *grupo_a\nPrimeiro parágrafo com palavras.\n-* seção\nOutra frase de teste.\n**** *doc_2\nSegundo documento."
    built = CorpusBuilder().build(text)
    try:
        assert built.corpus.getucinb() == 2
        assert built.corpus.getucenb() >= 2
        assert built.corpus.getwordnb() > 0
        assert built.corpus.parametres["ucemethod"] == 1
        assert built.corpus.parametres["ucesize"] == 40
        assert built.db_path.exists()
    finally:
        built.close()
    assert not built.db_path.exists()


def test_builder_handles_plain_text_with_same_fallback_document() -> None:
    built = CorpusBuilder(uce_size=20).build("Texto sem marcador com números 123.", remove_numbers=True)
    try:
        assert built.corpus.getucinb() == 1
        assert all("123" not in word for word in built.corpus.formes)
    finally:
        built.close()
