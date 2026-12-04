# -*- coding: utf-8 -*-
"""Completa NCM, Origem e ICMS que faltam numa resposta do Coupa (Vale / Vale Base Metais).

Duas entradas:
- `completar_listas`: a grade de itens que o vendedor mandou pelo portal (listas ncms/origens/icms).
- `completar_planilha`: a Planilha Base (.xlsx, aba ORÇAMENTO) antes de ir ao Cotafrete gerar o DAV.

Só preenche campo VAZIO: o que o vendedor digitou não muda. A sugestão vem do Claude
(api.anthropic.com, chave ANTHROPIC_API_KEY) a partir do texto do produto.
Sem chave, com IA desligada (COMPLETAR_FISCAL_IA=0) ou com erro na API: segue sem sugerir.
O robô só salva RASCUNHO no Coupa: o vendedor confere antes de enviar ao cliente.
"""
import hashlib
import io
import json
import logging
import os
import re
from typing import Callable, Dict, List, Optional, Tuple

logger = logging.getLogger("ValeApp")

URL_API = "https://api.anthropic.com/v1/messages"
MODELO_PADRAO = "claude-sonnet-5-5"
MAX_TEXTO = 800
ORIGENS = tuple(str(n) for n in range(9))   # tabela A da NF-e: 0 a 8
IMPORTADAS = {"1", "2", "3", "8"}

_SCHEMA = {
    "type": "object",
    "properties": {
        "ncm": {"type": "string", "description": "NCM com 8 dígitos, sem pontos. Vazio se não souber."},
        "origem": {"type": "string", "enum": list(ORIGENS)},
        "icms": {"type": "number", "description": "Alíquota de ICMS em %, ex.: 17, 12, 4."},
    },
    "required": ["ncm", "origem", "icms"],
    "additionalProperties": False,
}

_CACHE: Dict[str, Dict[str, str]] = {}


def ligado() -> bool:
    return (os.environ.get("COMPLETAR_FISCAL_IA", "1").strip() != "0"
            and bool(os.environ.get("ANTHROPIC_API_KEY", "").strip()))


def _sistema() -> str:
    uf = os.environ.get("UF_EMPRESA", "ES").strip().upper() or "ES"
    return (
        "Você é um analista fiscal brasileiro. Para o produto descrito, devolva:\n"
        "- ncm: o código NCM (8 dígitos) mais provável na TIPI vigente; string vazia se o texto não permitir;\n"
        "- origem: código de origem da mercadoria (tabela A da NF-e, 0 a 8). Use 0 (nacional) quando o texto "
        "não indicar importação; produtos tipicamente importados (eletrônicos de marcas estrangeiras sem "
        "fabricação nacional) podem ser 2;\n"
        f"- icms: alíquota de ICMS em % para venda de um revendedor de {uf} a empresa contribuinte "
        "(cliente Vale). Mercadoria importada (origem 1, 2, 3 ou 8) em venda interestadual usa 4%."
    )


def _ncm_valido(ncm: str) -> str:
    d = re.sub(r"\D", "", str(ncm or ""))
    if len(d) != 8:
        return ""
    cap = int(d[:2])
    return d if 1 <= cap <= 97 and cap != 77 else ""


def _icms_valido(icms) -> str:
    try:
        v = float(icms)
    except (TypeError, ValueError):
        return ""
    if not 0 <= v <= 35:
        return ""
    return str(int(v)) if v == int(v) else f"{v:.2f}".rstrip("0").rstrip(".")


def sugerir(produto: str, http=None) -> Dict[str, str]:
    """{'ncm': '84137090', 'origem': '0', 'icms': '17'}; campo vazio quando não deu para sugerir."""
    vazio = {"ncm": "", "origem": "", "icms": ""}
    texto = re.sub(r"\s+", " ", str(produto or "")).strip()[:MAX_TEXTO]
    if not texto or not ligado():
        return vazio
    chave = hashlib.sha1(texto.upper().encode("utf-8")).hexdigest()
    if chave in _CACHE:
        return dict(_CACHE[chave])
    if http is None:
        import requests as http  # noqa: N813 — import tardio: os testes trocam o cliente
    try:
        resp = http.post(
            URL_API,
            headers={
                "x-api-key": os.environ.get("ANTHROPIC_API_KEY", "").strip(),
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": os.environ.get("ANTHROPIC_MODEL_FISCAL", MODELO_PADRAO).strip() or MODELO_PADRAO,
                "max_tokens": 4000,
                "system": _sistema(),
                "output_config": {"format": {"type": "json_schema", "schema": _SCHEMA}},
                "messages": [{"role": "user", "content": texto}],
            },
            timeout=30,
        )
        if resp.status_code != 200:
            logger.warning(f"   ⚠️ Claude (NCM/Origem/ICMS) retornou status {resp.status_code}: {str(resp.text)[:160]}")
            return vazio
        blocos = resp.json().get("content") or []
        texto_json = next((b.get("text") for b in blocos if b.get("type") == "text"), "{}")
        dados = json.loads(texto_json or "{}")
    except Exception as e:  # noqa: BLE001 — rede, JSON: segue sem sugestão
        logger.warning(f"   ⚠️ Falha ao pedir NCM/Origem/ICMS ao Claude: {e}")
        return vazio

    origem = str(dados.get("origem") or "").strip()
    resultado = {
        "ncm": _ncm_valido(dados.get("ncm")),
        "origem": origem if origem in ORIGENS else "",
        "icms": _icms_valido(dados.get("icms")),
    }
    _CACHE[chave] = dict(resultado)
    return resultado


def _vazio(v) -> bool:
    return v is None or str(v).strip() == ""


def faltando(ncm, origem, icms) -> bool:
    return _vazio(ncm) or _vazio(origem) or _vazio(icms)


def completar_item(idx: int, produto: str, ncms: list, origens: list, icms: list,
                   sugerir_fn: Callable[[str], Dict[str, str]] = sugerir) -> List[str]:
    """Completa (no lugar) a posição `idx` das três listas. Devolve os nomes dos campos preenchidos."""
    for lista in (ncms, origens, icms):
        while len(lista) <= idx:
            lista.append("")
    if not faltando(ncms[idx], origens[idx], icms[idx]):
        return []
    sug = sugerir_fn(produto)
    preenchidos = []
    for nome, lista, chave in (("NCM", ncms, "ncm"), ("Origem", origens, "origem"), ("ICMS", icms, "icms")):
        if _vazio(lista[idx]) and sug.get(chave):
            lista[idx] = sug[chave]
            preenchidos.append(nome)
    if preenchidos:
        logger.info(f"      🤖 Item {idx+1}: {', '.join(preenchidos)} sugerido(s) pelo Claude "
                    f"(NCM {ncms[idx] or '-'} | Origem {origens[idx] or '-'} | ICMS {icms[idx] or '-'})")
    return preenchidos


# ----------------------------------------------------------------------------- Planilha Base

def _norm(s) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip().upper()


def completar_planilha(conteudo: bytes,
                       sugerir_fn: Callable[[str], Dict[str, str]] = sugerir) -> Tuple[bytes, int]:
    """Preenche NCM/ORIGEM/ICMS % vazios da aba ORÇAMENTO. Devolve (xlsx, células preenchidas).

    Linha com CÓDIGO HSE é pulada (o Cotafrete ignora NCM/Origem/ICMS nela).
    Qualquer erro (arquivo que não é xlsx, aba ausente): devolve o original sem mexer.
    """
    if not ligado():
        return conteudo, 0
    try:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(conteudo))
        ws = next((w for w in wb.worksheets if _norm(w.title) == "ORCAMENTO"), None)
        if ws is None:
            return conteudo, 0
        # cabeçalho na linha 1; o Nº antes do PRODUTO (layout novo) desloca as colunas
        cab = {_norm(c.value): c.column for c in ws[1] if c.value is not None}
        col = {k: cab.get(k) for k in ("PRODUTO", "CODIGO HSE", "NCM", "ORIGEM", "ICMS %")}
        if not all(col[k] for k in ("PRODUTO", "NCM", "ORIGEM", "ICMS %")):
            return conteudo, 0
        total = 0
        for r in range(2, ws.max_row + 1):
            produto = ws.cell(r, col["PRODUTO"]).value
            if _vazio(produto) or _norm(produto).startswith("OBSERVA"):
                continue
            if col["CODIGO HSE"] and not _vazio(ws.cell(r, col["CODIGO HSE"]).value):
                continue
            c_ncm, c_ori, c_icms = (ws.cell(r, col[k]) for k in ("NCM", "ORIGEM", "ICMS %"))
            if not faltando(c_ncm.value, c_ori.value, c_icms.value):
                continue
            sug = sugerir_fn(str(produto))
            if _vazio(c_ncm.value) and sug.get("ncm"):
                c_ncm.value = sug["ncm"]
                total += 1
            if _vazio(c_ori.value) and sug.get("origem"):
                c_ori.value = int(sug["origem"])
                total += 1
            if _vazio(c_icms.value) and sug.get("icms"):
                c_icms.value = float(sug["icms"])
                total += 1
        if not total:
            return conteudo, 0
        saida = io.BytesIO()
        wb.save(saida)
        logger.info(f"   🤖 Planilha Base: {total} campo(s) de NCM/Origem/ICMS sugerido(s) pelo Claude.")
        return saida.getvalue(), total
    except Exception as e:  # noqa: BLE001
        logger.warning(f"   ⚠️ Não deu para completar a Planilha Base com o Claude: {e}")
        return conteudo, 0
