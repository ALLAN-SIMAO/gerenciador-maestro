# -*- coding: utf-8 -*-
"""Campos a mais da linha do COTAÇÕES.json nos robôs do Coupa (Vale e Vale Base Metals).

CNPJ ENTREGA: o CNPJ que o Coupa escreve no endereço de entrega do item, por exemplo
    1123 | Guaíba:PRT:1001 / Praia do Leste S/N / 33592510005547 / 23860-000 Mangaratiba RJ
(às vezes formatado: 33931478/0002-75). Gravado só com os 14 dígitos.
DESCRIÇÕES: todos os textos do item (título, descrição, texto do item, texto de compra), sem repetir.
A coluna DESCRIÇÃO continua com uma descrição só por item.
"""
import re

CAMPO_CNPJ = "CNPJ ENTREGA"
CAMPO_DESCRICOES = "DESCRIÇÕES"

_RE_CNPJ = re.compile(r'(?<!\d)(\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2})(?!\d)')
_VAZIOS = ('', 'nenhum', 'none', 'n/a')
_ROTULOS = (('titulo', 'TÍTULO'), ('descricao', 'DESCRIÇÃO'), ('texto_item', 'TEXTO DO ITEM'),
            ('texto_compra', 'TEXTO DE COMPRA'))


def cnpj_do_endereco(texto):
    """CNPJ (14 dígitos) do endereço de entrega; '' se não houver."""
    m = _RE_CNPJ.search(str(texto or ''))
    return re.sub(r'\D', '', m.group(1)) if m else ''


def descricoes_do_item(item):
    """[(rótulo, texto)] de todos os textos do item, sem vazios nem repetidos."""
    vistos, saida = set(), []
    for chave, rotulo in _ROTULOS:
        texto = str(item.get(chave) or '').strip()
        if texto.lower() in _VAZIOS or texto.lower() in vistos:
            continue
        vistos.add(texto.lower())
        saida.append((rotulo, texto))
    return saida


def extras_json(ev):
    """{CNPJ ENTREGA, DESCRIÇÕES} do evento; campo sem conteúdo fica de fora."""
    itens = [i for i in (ev or {}).get('itens') or [] if isinstance(i, dict)]
    varios = len(itens) > 1

    cnpjs = []
    for it in itens:
        c = str(it.get('cnpj_entrega') or '').strip()
        if c and c not in cnpjs:
            cnpjs.append(c)

    blocos = []
    for it in itens:
        textos = descricoes_do_item(it)
        if not textos:
            continue
        cab = [f"(Item {it.get('item_num', '')})"] if varios else []
        blocos.append("\n".join(cab + [f"{r}: {t}" for r, t in textos]))

    extras = {}
    if cnpjs:
        extras[CAMPO_CNPJ] = "\n".join(cnpjs)
    if blocos:
        extras[CAMPO_DESCRICOES] = "\n\n".join(blocos)
    return extras
