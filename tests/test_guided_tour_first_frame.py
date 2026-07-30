"""O tutorial guiado nao pode piscar um card vazio antes do primeiro passo.

Regressao: _build_card() posicionava o card em (20, 20) no momento da
construcao, quando o titulo ainda estava vazio e o tamanho real nao havia
sido calculado. O usuario via, por um instante, um card sem titulo no canto
superior esquerdo antes de ele saltar para a posicao correta -- parecia uma
janela antiga aparecendo antes da certa.
"""

from __future__ import annotations

import pytest

try:
    import customtkinter
    HAS_CTK = True
except ImportError:  # pragma: no cover
    HAS_CTK = False

pytestmark = pytest.mark.skipif(not HAS_CTK, reason="CustomTkinter nao disponivel")


def _steps():
    from src.ui.widgets.guided_tour import TourStep

    rect = (40, 56, 1180, 190)
    return [
        TourStep(
            title="Bem-vindo",
            message="Mensagem do primeiro passo do tutorial guiado.",
            target_getter=lambda: rect,
            fallback_rect=rect,
        ),
        TourStep(
            title="Importar",
            message="Segundo passo.",
            target_getter=lambda: (24, 56, 170, 110),
            fallback_rect=(24, 56, 170, 110),
        ),
    ]


def test_tour_card_is_never_placed_before_it_has_content():
    """Espiona as chamadas de place() em vez de olhar o estado final.

    O bug era um quadro TRANSITORIO: o card era posicionado em (20, 20) sem
    titulo e, no mesmo ciclo de eventos, saltava para o lugar certo. Medir o
    estado depois de start() nao acusa nada -- o card ja foi reposicionado.
    Por isso o teste registra a SEQUENCIA de chamadas de place().
    """
    from unittest.mock import patch

    from src.ui.widgets.guided_tour import GuidedTour

    try:
        root = customtkinter.CTk()
    except Exception as exc:
        pytest.skip(f"Tk indisponível no ambiente atual: {exc}")

    place_calls: list[tuple[int, object]] = []
    original_place = customtkinter.CTkFrame.place

    def _spy_place(self, *args, **kwargs):
        place_calls.append((id(self), dict(kwargs)))
        return original_place(self, *args, **kwargs)

    try:
        root.geometry("1280x800")
        root.update_idletasks()

        tour = GuidedTour(root, _steps())
        assert tour._card is None, "o card nao deve existir antes de start()"

        with patch.object(customtkinter.CTkFrame, "place", _spy_place):
            tour.start()
            root.update_idletasks()

        card = tour._card
        assert card is not None
        assert tour._title_label.cget("text") == "Bem-vindo"

        card_places = [kw for wid, kw in place_calls if wid == id(card)]
        assert card_places, "o card precisa ser posicionado durante start()"

        # A PRIMEIRA vez que o card aparece ja tem de ser na posicao calculada.
        first = card_places[0]
        assert (first.get("x"), first.get("y")) != (20, 20), (
            "o card foi exibido na posicao provisoria do canto antes de ter "
            f"conteudo: {first}"
        )

        tour.close()
    finally:
        customtkinter.CTkFrame.place = original_place
        try:
            root.destroy()
        except Exception:
            pass


def test_tour_card_repositions_between_steps():
    """Guarda: avancar de passo continua reposicionando o card."""
    from src.ui.widgets.guided_tour import GuidedTour

    try:
        root = customtkinter.CTk()
    except Exception as exc:
        pytest.skip(f"Tk indisponível no ambiente atual: {exc}")

    try:
        root.geometry("1280x800")
        root.update_idletasks()

        tour = GuidedTour(root, _steps())
        tour.start()
        root.update_idletasks()
        first = tour._last_card_geometry

        tour._show_step(1)
        root.update_idletasks()

        assert tour._title_label.cget("text") == "Importar"
        assert tour._last_card_geometry is not None
        assert tour._card.place_info(), "card perdeu o posicionamento ao trocar de passo"
        # A geometria pode coincidir, mas o card precisa seguir posicionado.
        assert first is not None

        tour.close()
    finally:
        try:
            root.destroy()
        except Exception:
            pass
