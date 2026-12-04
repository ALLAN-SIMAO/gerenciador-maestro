# -*- coding: utf-8 -*-
"""Cliente da Planilha Base vazio: usa o CNPJ salvo na cotação.

A Planilha Base tem a linha "Cliente (Código ou CNPJ/CPF)" no rodapé da aba ORÇAMENTO (rótulo na coluna do
PRODUTO, valor na coluna seguinte). O Cotafrete recusa a planilha sem cliente. Quando o vendedor não preenche,
a ponte do DAV (ponte_dav.py) coloca o CNPJ ENTREGA que o robô da Vale salvou na linha da cotação
(COTAÇÕES.json; ver bots/itens/extras_cotacao.py). O HSE aceita o CNPJ no lugar do código do cliente.
"""
import io
import logging
import re
import unicodedata
from typing import Callable, Iterable, Optional, Tuple

logger = logging.getLogger('ponte_dav')

CAMPO_CNPJ = "CNPJ ENTREGA"
SEM_CLIENTE = ("A Planilha Base está sem o Cliente (Código ou CNPJ/CPF, célula C31) e o evento não trouxe o CNPJ. "
               "Preencha o Cliente na planilha e envie de novo.")


def _norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip().upper()


def _vazio(v) -> bool:
    return v is None or not str(v).strip()


def cnpj_da_cotacao(numero, linhas: Iterable[dict]) -> str:
    """CNPJ ENTREGA da linha da cotação (o primeiro, se houver mais de um); '' se não houver."""
    numero = str(numero or "").strip()
    if not numero:
        return ""
    for linha in linhas or []:
        if isinstance(linha, dict) and str(linha.get("COTAÇÃO") or "").strip() == numero:
            cnpj = str(linha.get(CAMPO_CNPJ) or "").strip().split("\n")[0].strip()
            if cnpj:
                return cnpj
    return ""


def _linhas_salvas():
    from nucleo.planilha_manager import planilha_manager
    planilha_manager.iniciar()
    with planilha_manager.lock:
        return list(planilha_manager.cotacoes.get("COTAÇÃO", []))


def completar_cliente(conteudo: bytes, evento,
                      linhas_fn: Callable[[], Iterable[dict]] = _linhas_salvas) -> Tuple[bytes, Optional[str], bool]:
    """Preenche o Cliente vazio da aba ORÇAMENTO com o CNPJ da cotação.

    Devolve (xlsx, cnpj usado ou None, sem_cliente). sem_cliente=True: Cliente vazio e a cotação sem CNPJ salvo
    (o Cotafrete vai recusar). Cliente já preenchido ou qualquer erro: devolve o original sem mexer.
    """
    try:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(conteudo))
        ws = next((w for w in wb.worksheets if _norm(w.title) == "ORCAMENTO"), None)
        if ws is None:
            return conteudo, None, False
        col = next((c for c in range(1, 6) if _norm(ws.cell(1, c).value) == "PRODUTO"), 1)
        celula = next((ws.cell(r, col + 1) for r in range(2, ws.max_row + 1)
                       if _norm(ws.cell(r, col).value).startswith("CLIENTE")), None)
        if celula is None or not _vazio(celula.value):
            return conteudo, None, False
        cnpj = cnpj_da_cotacao(evento, linhas_fn())
        if not cnpj:
            return conteudo, None, True
        celula.value = cnpj
        saida = io.BytesIO()
        wb.save(saida)
        logger.info("Planilha Base %s: Cliente vazio, usado o CNPJ %s salvo na cotação.", evento, cnpj)
        return saida.getvalue(), cnpj, False
    except Exception as e:  # noqa: BLE001
        logger.warning("Planilha Base %s: não deu para completar o Cliente: %s", evento, e)
        return conteudo, None, False
