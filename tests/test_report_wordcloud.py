from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from src.core.report_generator import ReportGenerator


def test_wordcloud_report_lists_requested_n_and_word_frequencies(tmp_path):
    result = SimpleNamespace(
        image_path=None,
        word_frequencies={"ensino": 12, "dados": 30, "ética": 7},
        words_displayed=3,
    )
    report = ReportGenerator(tmp_path).generate_generic_report(
        analysis_name="Nuvem de palavras",
        analysis_type="wordcloud",
        params={"max_words": 50},
        result=result,
    )
    html = Path(report).read_text(encoding="utf-8")
    assert "Palavras solicitadas (N)" in html and "<td>50</td>" in html
    assert "Palavras exibidas e frequências" in html
    assert html.index("dados") < html.index("ensino") < html.index("ética")
    assert "<td>30</td>" in html
