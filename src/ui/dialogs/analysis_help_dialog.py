"""Pop-up "?" com o guia rápido de cada teste (o que faz, o que significa, como ler).

Mesmo padrão do pop-up de abertura (MainWindow._show_startup_popup). O texto
vem de src/core/analysis_guide.py, a mesma fonte da ajuda HTML.
"""

from __future__ import annotations

from typing import Any, Callable, Optional

import customtkinter as ctk

from ...core.analysis_guide import GUIDES, AnalysisGuide, guides_by_group, resolve_guide_key
from ..help_pages import open_help_page
from ..styles import FONTS, apply_dwm_to_widget, get_themed_color

_WIDTH, _HEIGHT = 640, 600


class AnalysisHelpDialog:
    """Janela única de guia; navega entre o índice e os testes sem reabrir."""

    def __init__(self, parent: Any, key: Optional[str] = None,
                 open_help: Optional[Callable[[str, Optional[str]], Any]] = None) -> None:
        self.parent = parent
        self.open_help = open_help or open_help_page
        self.current: Optional[AnalysisGuide] = None
        self.window = ctk.CTkToplevel(parent)
        self.window.title("Guia do teste")
        self.window.geometry(f"{_WIDTH}x{_HEIGHT}")
        self.window.minsize(480, 380)
        self.window.transient(parent)
        try:
            self.window.update_idletasks()
            x = parent.winfo_rootx() + (parent.winfo_width() - _WIDTH) // 2
            y = parent.winfo_rooty() + (parent.winfo_height() - _HEIGHT) // 2
            self.window.geometry(f"+{max(0, x)}+{max(0, y)}")
        except Exception:
            pass
        self.window.after(50, lambda: apply_dwm_to_widget(self.window))

        content = ctk.CTkFrame(self.window, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=24, pady=(20, 8))
        self.title_label = ctk.CTkLabel(content, text="", font=("Segoe UI", 16, "bold"), anchor="w", justify="left")
        self.title_label.pack(anchor="w", fill="x", pady=(0, 2))
        self.subtitle_label = ctk.CTkLabel(content, text="", font=("Segoe UI", 9),
                                           text_color=get_themed_color("text_secondary"), anchor="w")
        self.subtitle_label.pack(anchor="w", pady=(0, 12))
        self.text_box = ctk.CTkTextbox(
            content, font=FONTS["body"], wrap="word",
            fg_color=get_themed_color("background"), border_width=1,
            border_color=get_themed_color("border"), corner_radius=3,
        )
        self.text_box.pack(fill="both", expand=True)
        self._configure_tags()

        ctk.CTkFrame(self.window, height=1, fg_color=get_themed_color("border")).pack(fill="x", side="bottom")
        buttons = ctk.CTkFrame(self.window, fg_color="transparent")
        buttons.pack(fill="x", side="bottom", padx=12, pady=8)
        ctk.CTkButton(
            buttons, text="OK", width=80, height=26,
            fg_color=get_themed_color("primary"), hover_color=get_themed_color("primary_hover"),
            text_color=("#FFFFFF", "#FFFFFF"), border_width=0, corner_radius=3,
            command=self.window.destroy,
        ).pack(side="right")
        self.help_button = self._secondary_button(buttons, "Abrir ajuda completa", self._open_full_help, 160)
        self.help_button.pack(side="right", padx=(0, 8))
        self.index_button = self._secondary_button(buttons, "Todos os testes", self.show_index, 130)
        self.index_button.pack(side="left")
        self.window.bind("<Escape>", lambda _event: self.window.destroy())

        guide = GUIDES.get(resolve_guide_key(key) or "")
        if guide is not None:
            self.show_guide(guide)
        else:
            self.show_index()
        try:
            self.window.lift()
            self.window.focus_force()
        except Exception:
            pass

    # ------------------------------------------------------------------ layout
    @staticmethod
    def _secondary_button(parent, text, command, width):
        return ctk.CTkButton(
            parent, text=text, width=width, height=26,
            fg_color=get_themed_color("button"), hover_color=get_themed_color("button_hover"),
            text_color=get_themed_color("text"), border_width=1,
            border_color=get_themed_color("border"), corner_radius=3, command=command,
        )

    def _native(self):
        return getattr(self.text_box, "_textbox", self.text_box)

    @staticmethod
    def _tk_color(name: str) -> str:
        """Cor do tema no modo atual (tags do Tk não aceitam o par claro/escuro)."""
        color = get_themed_color(name)
        if isinstance(color, (tuple, list)):
            return color[1] if ctk.get_appearance_mode().lower() == "dark" else color[0]
        return str(color)

    def _configure_tags(self) -> None:
        native = self._native()
        base = FONTS["body"]
        family = base[0] if isinstance(base, (tuple, list)) else "Segoe UI"
        size = int(base[1]) if isinstance(base, (tuple, list)) and len(base) > 1 else 11
        try:
            native.tag_configure("heading", font=(family, size + 1, "bold"), spacing1=10, spacing3=4)
            native.tag_configure("bold", font=(family, size, "bold"))
            native.tag_configure("bullet", lmargin1=8, lmargin2=22, spacing3=3)
            native.tag_configure("para", spacing3=6)
            native.tag_configure("muted", foreground=self._tk_color("text_secondary"))
            native.tag_configure("link", foreground=self._tk_color("primary"), underline=True)
            native.tag_bind("link", "<Enter>", lambda _e: native.configure(cursor="hand2"))
            native.tag_bind("link", "<Leave>", lambda _e: native.configure(cursor=""))
        except Exception:
            pass

    def _clear(self) -> None:
        self.text_box.configure(state="normal")
        self.text_box.delete("1.0", "end")

    def _write(self, text: str, *tags: str) -> None:
        self._native().insert("end", text, tags)

    # ------------------------------------------------------------------ content
    def show_guide(self, guide: AnalysisGuide) -> None:
        self.current = guide
        self.window.title(f"Guia do teste — {guide.title}")
        self.title_label.configure(text=guide.title)
        self.subtitle_label.configure(text=f"{guide.group} · o que faz, o que significa e como interpretar")
        self._clear()
        self._write("O que faz\n", "heading")
        self._write(guide.what + "\n", "para")
        self._write("Quando usar\n", "heading")
        self._write(guide.when + "\n", "para")
        if guide.concepts:
            self._write("O que significa\n", "heading")
            for term, definition in guide.concepts:
                self._write("•  ", "bullet")
                self._write(term + ": ", "bullet", "bold")
                self._write(definition + "\n", "bullet")
        self._write("Como interpretar\n", "heading")
        for output, reading in guide.how_to_read:
            self._write("•  ", "bullet")
            self._write(output + ": ", "bullet", "bold")
            self._write(reading + "\n", "bullet")
        if guide.cautions:
            self._write("Cuidados\n", "heading")
            for caution in guide.cautions:
                self._write("•  " + caution + "\n", "bullet")
        if guide.reference:
            self._write("\nReferência: " + guide.reference + "\n", "muted")
        self.text_box.configure(state="disabled")
        self.help_button.configure(state="normal")
        self.index_button.configure(state="normal")

    def show_index(self) -> None:
        self.current = None
        self.window.title("Guia dos testes")
        self.title_label.configure(text="Guia dos testes")
        self.subtitle_label.configure(text="Clique em um teste para ver o que ele faz e como interpretar")
        self._clear()
        native = self._native()
        for group, guides in guides_by_group():
            self._write(group + "\n", "heading")
            for guide in guides:
                tag = f"guide_{guide.key}"
                self._write("•  ", "bullet")
                self._write(guide.title, "bullet", "link", tag)
                self._write("\n", "bullet")
                try:
                    native.tag_bind(tag, "<Button-1>", lambda _e, g=guide: self.show_guide(g))
                except Exception:
                    pass
        self.text_box.configure(state="disabled")
        self.index_button.configure(state="disabled")

    def _open_full_help(self) -> None:
        if self.current is not None:
            self.open_help(self.current.help_page, self.current.help_anchor)
        else:
            self.open_help("analises", "guia-testes")


def show_analysis_help(parent: Any, key: Optional[str] = None,
                       open_help: Optional[Callable[[str, Optional[str]], Any]] = None) -> AnalysisHelpDialog:
    """Abre o guia do teste ``key`` (tipo da análise ou rótulo da aba); sem chave, o índice."""
    return AnalysisHelpDialog(parent, key, open_help=open_help)


def add_help_button(row: Any, owner: Any, key: str, *, height: int = 26) -> ctk.CTkButton:
    """Botão "?" para janelas de análise próprias (empacotado à direita da linha)."""
    button = ctk.CTkButton(
        row, text="?", width=36, height=height,
        fg_color=get_themed_color("button"), hover_color=get_themed_color("button_hover"),
        text_color=get_themed_color("text"), border_width=1,
        border_color=get_themed_color("border"), corner_radius=3,
        command=lambda: show_analysis_help(owner, key),
    )
    button.pack(side="right", padx=(0, 8))
    return button


__all__ = ["AnalysisHelpDialog", "add_help_button", "show_analysis_help"]
