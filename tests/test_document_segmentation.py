from __future__ import annotations

import pytest

from src.importers.document_segmentation import (
    describe_segmentation,
    detect_documents,
    segmentation_metadata,
    segmentation_to_iramuteq,
)


def _names(segmentation):
    return [name for name, _body in segmentation.documents]


def test_markdown_uses_shallowest_repeated_level():
    text = "# Capa\nNota.\n\n## Doc A\n### Pagina 1\nTexto A.\n\n## Doc B\nTexto B.\n"
    seg = detect_documents(text)
    assert seg is not None and seg.strategy == "markdown"
    assert _names(seg) == ["preambulo", "Doc A", "Doc B"]
    assert "Pagina 1\nTexto A." in seg.documents[1][1]


def test_numbered_labels_split_interviews_and_drop_label_only_lines():
    text = (
        "ENTREVISTA 1\nEu trabalho na escola ha dez anos.\n\n"
        "ENTREVISTA 2\nA gestao mudou muito depois da pandemia.\n\n"
        "Entrevista 3 - Maria, 45 anos\nNao sei dizer.\n"
    )
    seg = detect_documents(text)
    assert seg is not None and seg.strategy == "numbered_labels"
    assert _names(seg) == ["ENTREVISTA 1", "ENTREVISTA 2", "Entrevista 3 - Maria, 45 anos"]
    assert seg.documents[0][1] == "Eu trabalho na escola ha dez anos."


def test_numbered_label_line_with_speech_stays_in_body():
    text = (
        "E1: eu acho que a escola precisa de mais apoio dos pais\nmais texto\n"
        "E2: na minha opiniao o problema principal e a falta de verba\noutro texto\n"
    )
    seg = detect_documents(text)
    assert seg is not None
    assert seg.documents[0][1].startswith("E1: eu acho que")


def test_structural_labels_do_not_split_a_single_law():
    text = (
        "Art. 1 Fica instituida a politica de IA.\n"
        "Art. 2 Para os fins desta resolucao, considera-se:\n"
        "Capitulo 3\nDisposicoes finais.\n"
        "Pagina 4\n"
    )
    assert detect_documents(text) is None


def test_repeated_same_number_is_not_a_document_series():
    text = "Participante 1\nfala\n\nParticipante 1\noutra fala\n"
    assert detect_documents(text) is None


def test_dates_and_plain_prose_are_not_labels():
    text = "Reuniao 12/03 com a equipe.\nReuniao 15/03 com a equipe.\nOntem 3 pessoas vieram ao encontro da associacao de moradores.\n"
    assert detect_documents(text) is None


def test_separator_lines_split_documents():
    text = "Primeiro texto sobre saude.\n---\nSegundo texto sobre educacao.\n=====\nTerceiro texto.\n"
    seg = detect_documents(text)
    assert seg is not None and seg.strategy == "separators"
    assert seg.document_count == 3


def test_docx_heading_styles_split_documents():
    text = "Relatorio geral\n\nEscola Norte\nTexto norte.\n\nEscola Sul\nTexto sul.\n"
    headings = [[0, "Relatorio geral"], [1, "Escola Norte"], [1, "Escola Sul"]]
    seg = detect_documents(text, heading_lines=headings)
    assert seg is not None and seg.strategy == "docx_headings"
    assert _names(seg) == ["Escola Norte", "Escola Sul"] or _names(seg) == ["preambulo", "Escola Norte", "Escola Sul"]


@pytest.mark.parametrize(
    "text",
    [
        "Um texto corrido sem estrutura.\n\nOutro paragrafo qualquer.",
        "# Titulo unico\nCorpo.",
        "**** *doc_1\n## A\nx\n## B\ny",
        "",
    ],
)
def test_no_segmentation_without_repeated_structure(text):
    assert detect_documents(text) is None


def test_serialization_and_preview_summary():
    seg = detect_documents("## Norma A\ntexto a\n## Norma A\ntexto b\n")
    assert seg is not None
    out = segmentation_to_iramuteq(seg.documents)
    assert [ln for ln in out.splitlines() if ln.startswith("****")] == ["**** *doc_norma_a", "**** *doc_norma_a_2"]
    summary = describe_segmentation(segmentation_metadata(seg))
    assert "Documentos: 2" in summary and "títulos Markdown" in summary


def test_docx_importer_records_heading_styles(tmp_path):
    docx = pytest.importorskip("docx")
    from src.importers.docx_importer import DOCXImporter

    document = docx.Document()
    document.add_heading("Escola Norte", level=1)
    document.add_paragraph("Texto norte.")
    document.add_heading("Escola Sul", level=1)
    document.add_paragraph("Texto sul.")
    path = tmp_path / "escolas.docx"
    document.save(path)

    result = DOCXImporter().extract(str(path))
    assert result.metadata["heading_lines"] == [[1, "Escola Norte"], [1, "Escola Sul"]]
    seg = detect_documents(result.text, heading_lines=result.metadata["heading_lines"])
    assert seg is not None and _names(seg) == ["Escola Norte", "Escola Sul"]
