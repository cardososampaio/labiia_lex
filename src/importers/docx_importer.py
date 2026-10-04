"""
DOCXImporter - Importador para arquivos Word (.docx).
======================================================
Usa python-docx para extrair texto de documentos Word.
Extrai parágrafos e texto de tabelas.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional

from .base_importer import BaseImporter, ImportResult, ImporterError
from ..utils.logger import get_logger


class DOCXImporter(BaseImporter):
    """
    Importador para arquivos Microsoft Word (.docx).
    
    Características:
    - Extrai texto de parágrafos
    - Extrai texto de tabelas
    - Preserva estrutura básica do documento
    """
    
    SUPPORTED_EXTENSIONS: List[str] = ['.docx']
    
    def __init__(self) -> None:
        super().__init__()
        self._logger = get_logger(__name__)
        self._docx_module = None
    
    def _ensure_docx(self) -> None:
        """Importa python-docx sob demanda."""
        if self._docx_module is None:
            try:
                import docx
                self._docx_module = docx
            except ImportError:
                raise ImporterError(
                    what="Biblioteca python-docx não encontrada.",
                    why="O python-docx é necessário para ler arquivos Word.",
                    how="Instale com: pip install python-docx"
                )
    
    def can_handle(self, file_path: str) -> bool:
        """
        Verifica se o arquivo é um documento Word.
        
        Args:
            file_path: Caminho do arquivo.
            
        Returns:
            True se for um arquivo .docx.
        """
        ext = self._get_file_extension(file_path)
        return ext in self.SUPPORTED_EXTENSIONS
    
    def extract(self, file_path: str) -> ImportResult:
        """
        Extrai texto de um arquivo DOCX.
        
        Args:
            file_path: Caminho do arquivo DOCX.
            
        Returns:
            ImportResult com o texto e metadados.
            
        Raises:
            ImporterError: Se houver erro na extração.
        """
        self._ensure_docx()
        path = self._validate_file_exists(file_path)
        warnings: List[str] = []
        
        # Verificar extensão (não suporta .doc antigo)
        if path.suffix.lower() == '.doc':
            raise ImporterError(
                what="Formato .doc (Word 97-2003) não é suportado.",
                why="O formato antigo do Word (.doc) requer bibliotecas adicionais.",
                how="Abra o arquivo no Word e salve como .docx (formato moderno)."
            )
        
        try:
            doc = self._docx_module.Document(path)
        except Exception as e:
            error_msg = str(e).lower()
            
            if "bad zip file" in error_msg or "not a valid" in error_msg:
                raise ImporterError(
                    what="O arquivo não parece ser um documento Word válido.",
                    why="O conteúdo não corresponde ao formato .docx esperado.",
                    how="Verifique se o arquivo é realmente um documento Word "
                        "e não está corrompido."
                )
            
            if "permission" in error_msg:
                raise ImporterError(
                    what="Sem permissão para ler o arquivo.",
                    why="O sistema operacional bloqueou o acesso.",
                    how="Verifique as permissões do arquivo ou feche o Word se estiver aberto."
                )
            
            self._logger.error(f"Erro ao abrir DOCX: {e}")
            raise ImporterError(
                what="Erro ao abrir o documento Word.",
                why=str(e),
                how="Verifique se o arquivo é um .docx válido e não está corrompido."
            )
        
        # Percorrer os blocos na ordem real do documento.  ``doc.paragraphs``
        # e ``doc.tables`` separados movem tabelas para o fim e perdem a
        # fronteira observável entre parágrafos e tabelas.
        document_blocks = []
        paragraphs_text = []
        heading_lines = []
        table_count = 0

        for block_type, block in self._iter_document_blocks(doc):
            if block_type == "paragraph":
                text = block.text.strip()
                if text:
                    paragraphs_text.append(text)
                    document_blocks.append(text)
                    level = self._heading_level(block)
                    if level is not None:
                        heading_lines.append([level, text])
                continue

            table_count += 1
            table_rows = []
            for row in block.rows:
                row_cells = []
                for cell in row.cells:
                    cell_text = cell.text.strip()
                    if cell_text:
                        row_cells.append(cell_text)
                if row_cells:
                    table_rows.append(" | ".join(row_cells))
            if table_rows:
                document_blocks.append("\n".join(table_rows))
        
        if table_count > 0:
            warnings.append(
                f"Documento contém {table_count} tabela(s). "
                "O texto das tabelas foi extraído e separado por '|'."
            )
        
        # Combinar parágrafos e tabelas
        text = "\n\n".join(document_blocks)
        
        if not text.strip():
            warnings.append("O documento está vazio ou não contém texto extraível.")
        
        # Metadados
        words = text.split()
        metadata = {
            'paragraph_count': len(paragraphs_text),
            'table_count': table_count,
            'block_count': len(document_blocks),
            'document_boundary': 'paragraph/table block order',
            # Títulos do Word (nível, texto) para detectar documentos em um
            # arquivo único; o estilo se perde na extração de texto puro.
            'heading_lines': heading_lines,
            'word_count': len(words),
            'char_count': len(text),
            'file_size': self._get_file_size(file_path),
            'file_size_formatted': self._format_file_size(self._get_file_size(file_path)),
        }
        
        self._logger.info(
            f"DOCX importado: {metadata['word_count']} palavras, "
            f"{metadata['paragraph_count']} parágrafos, "
            f"{table_count} tabelas"
        )
        
        return ImportResult(
            text=text,
            source_file=str(path),
            encoding="utf-8",  # python-docx retorna UTF-8
            warnings=warnings,
            metadata=metadata,
        )

    _HEADING_STYLE = re.compile(r"^(?:heading|t[ií]tulo|titre|encabezado|[uü]berschrift)\s*(\d)$", re.IGNORECASE)
    _TITLE_STYLE = re.compile(r"^(?:title|t[ií]tulo|titre)$", re.IGNORECASE)

    @classmethod
    def _heading_level(cls, paragraph) -> Optional[int]:
        """Nível do estilo de título do parágrafo (0 = Título), ou ``None``."""
        try:
            style = paragraph.style
        except Exception:
            return None
        candidates = [
            str(getattr(style, "name", "") or "").strip(),
            str(getattr(style, "style_id", "") or "").strip(),
        ]
        for value in candidates:
            match = cls._HEADING_STYLE.match(value.replace("_", " "))
            if match:
                return int(match.group(1))
            compact = re.match(r"^(?:Heading|Ttulo|Titulo)(\d)$", value)
            if compact:
                return int(compact.group(1))
            if cls._TITLE_STYLE.match(value):
                return 0
        return None

    @staticmethod
    def _iter_document_blocks(doc):
        """Yield paragraph/table blocks in their original DOCX order."""
        from docx.oxml.ns import qn
        from docx.table import Table
        from docx.text.paragraph import Paragraph

        body = doc.element.body
        for child in body.iterchildren():
            if child.tag == qn("w:p"):
                yield "paragraph", Paragraph(child, doc)
            elif child.tag == qn("w:tbl"):
                yield "table", Table(child, doc)
