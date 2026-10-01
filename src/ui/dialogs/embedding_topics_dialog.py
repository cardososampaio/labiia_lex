"""Parameter dialog for the optional local embedding topic model."""

from __future__ import annotations

from pathlib import Path
from tkinter import filedialog
from typing import Any, Dict, Optional

import customtkinter as ctk

from ...utils.paths import PathManager
from ..styles import FONTS, get_themed_color


class EmbeddingTopicsDialog(ctk.CTkToplevel):
    def __init__(self, parent, initial_params: Optional[Dict[str, Any]] = None):
        super().__init__(parent)
        params = dict(initial_params or {})
        self.title("Tópicos semânticos por embeddings")
        self.geometry("570x410")
        self.minsize(520, 390)
        self.transient(parent)
        self.grab_set()
        self.result: Optional[dict[str, Any]] = None
        self.model_path = ctk.StringVar(value=str(params.get(
            "model_path", PathManager.user_data_dir() / "models" / "paraphrase-multilingual-MiniLM-L12-v2"
        )))
        self.k = ctk.StringVar(value=str(params.get("k", 6)))
        self.unit_kind = ctk.StringVar(value=str(params.get("unit_kind", "uce")))
        self.seed = ctk.StringVar(value=str(params.get("random_state", 42)))
        self.batch = ctk.StringVar(value=str(params.get("batch_size", 16)))

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=22, pady=18)
        ctk.CTkLabel(body, text="Tópicos semânticos", font=FONTS["title"]).pack(anchor="w", pady=(0, 8))
        ctk.CTkLabel(
            body,
            text="O componente neural roda em processo isolado e só abre um modelo já instalado localmente.\n"
                 "O texto enviado ao modelo é o texto preparado que aparece no corpus.",
            justify="left", wraplength=510, text_color=get_themed_color("text_secondary"),
        ).pack(anchor="w", pady=(0, 14))

        self._entry_row(body, "Modelo local", self.model_path)
        browse = ctk.CTkButton(body, text="Localizar modelo…", command=self._browse, width=150)
        browse.pack(anchor="e", pady=(4, 12))
        self._entry_row(body, "Quantidade de tópicos (2–50)", self.k)
        self._entry_row(body, "Semente aleatória", self.seed)
        self._entry_row(body, "Unidade de análise", self.unit_kind, choices=("uce", "uci"))
        self._entry_row(body, "Lote de codificação (8–64)", self.batch)

        footer = ctk.CTkFrame(body, fg_color="transparent")
        footer.pack(fill="x", pady=(18, 0))
        ctk.CTkButton(footer, text="Cancelar", fg_color="transparent", command=self.destroy).pack(side="right", padx=(8, 0))
        ctk.CTkButton(footer, text="Executar", command=self._accept).pack(side="right")

    @staticmethod
    def _entry_row(parent, label: str, variable, *, choices: tuple[str, ...] = ()) -> None:
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=4)
        ctk.CTkLabel(row, text=label, width=230, anchor="w", font=FONTS["body"]).pack(side="left")
        if choices:
            ctk.CTkSegmentedButton(row, values=list(choices), variable=variable, width=190).pack(side="right")
        else:
            ctk.CTkEntry(row, textvariable=variable, width=250).pack(side="right")

    def _browse(self) -> None:
        selected = filedialog.askdirectory(
            parent=self, title="Selecione o snapshot local do modelo",
            initialdir=str(Path(self.model_path.get()).parent), mustexist=True,
        )
        if selected:
            self.model_path.set(selected)

    def _accept(self) -> None:
        try:
            k, seed, batch = int(self.k.get()), int(self.seed.get()), int(self.batch.get())
            if not 2 <= k <= 50 or not 8 <= batch <= 64:
                raise ValueError
            model_path = Path(self.model_path.get()).expanduser().resolve()
            if not model_path.is_dir():
                raise ValueError
        except (TypeError, ValueError, OSError):
            ctk.CTkLabel(self, text="Revise K, lote e o diretório do modelo.", text_color="#b42318").pack(pady=(0, 8))
            return
        self.result = {"k": k, "random_state": seed, "batch_size": batch,
                       "unit_kind": self.unit_kind.get(), "model_path": str(model_path),
                       "n_init": 10, "max_iter": 100, "min_freq": 2, "max_features": 2000}
        self.destroy()

    def get_result(self) -> Optional[dict[str, Any]]:
        self.wait_window()
        return self.result


__all__ = ["EmbeddingTopicsDialog"]
