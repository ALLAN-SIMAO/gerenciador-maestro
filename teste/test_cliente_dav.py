# -*- coding: utf-8 -*-
"""Cliente vazio na Planilha Base: a ponte do DAV usa o CNPJ ENTREGA salvo na cotação (nucleo/cliente_dav.py)."""
import io
import sys
import unittest
import warnings
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import openpyxl

from nucleo import cliente_dav as cd

MODELO = RAIZ.parent / 'portaismaestro' / 'public' / 'PLANILHA BASE.xlsx'
LINHAS = [{"COTAÇÃO": "999", "CNPJ ENTREGA": "11111111000111"},
          {"COTAÇÃO": "301015", "CNPJ ENTREGA": "33592510005547\n33931478000275"}]


def planilha(cliente=None, com_n=True):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "ORÇAMENTO"
    d = 1 if com_n else 0
    if com_n:
        ws.cell(1, 1, "Nº")
    ws.cell(1, 1 + d, "PRODUTO")
    ws.cell(2, 1 + d, "CADEIRA")
    ws.cell(10, 1 + d, "OBSERVAÇÕES:")
    ws.cell(15, 1 + d, "Cliente (Código ou CNPJ/CPF)")
    ws.cell(15, 2 + d, cliente)
    ws.cell(16, 1 + d, "Prazo de entrega (Dias)")
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def cliente_de(conteudo, linha=15, col=3):
    return openpyxl.load_workbook(io.BytesIO(conteudo)).worksheets[0].cell(linha, col).value


class ClienteDavTest(unittest.TestCase):
    def test_cnpj_da_cotacao(self):
        self.assertEqual(cd.cnpj_da_cotacao("301015", LINHAS), "33592510005547")
        self.assertEqual(cd.cnpj_da_cotacao(" 999 ", LINHAS), "11111111000111")
        self.assertEqual(cd.cnpj_da_cotacao("123", LINHAS), "")
        self.assertEqual(cd.cnpj_da_cotacao("", LINHAS), "")
        self.assertEqual(cd.cnpj_da_cotacao("5", [{"COTAÇÃO": "5"}, None]), "")

    def test_cliente_vazio_recebe_cnpj(self):
        saida, cnpj, sem = cd.completar_cliente(planilha(), "301015", lambda: LINHAS)
        self.assertEqual((cnpj, sem), ("33592510005547", False))
        self.assertEqual(cliente_de(saida), "33592510005547")

    def test_modelo_antigo_sem_coluna_n(self):
        saida, cnpj, _ = cd.completar_cliente(planilha(com_n=False), "999", lambda: LINHAS)
        self.assertEqual(cnpj, "11111111000111")
        self.assertEqual(cliente_de(saida, col=2), "11111111000111")

    def test_cliente_preenchido_pelo_vendedor_fica(self):
        original = planilha(cliente="4521")
        saida, cnpj, sem = cd.completar_cliente(original, "301015", lambda: LINHAS)
        self.assertEqual((cnpj, sem), (None, False))
        self.assertIs(saida, original)

    def test_cotacao_sem_cnpj_nao_mexe(self):
        original = planilha()
        saida, cnpj, sem = cd.completar_cliente(original, "777", lambda: LINHAS)
        self.assertEqual((cnpj, sem), (None, True))   # planilha e evento sem cliente
        self.assertIs(saida, original)

    def test_arquivo_invalido_devolve_original(self):
        self.assertEqual(cd.completar_cliente(b"xlsx", "301015", lambda: LINHAS), (b"xlsx", None, False))

    def test_modelo_real_do_portal(self):
        if not MODELO.exists():
            self.skipTest("PLANILHA BASE.xlsx do portal não encontrada")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            saida, cnpj, _ = cd.completar_cliente(MODELO.read_bytes(), "301015", lambda: LINHAS)
            self.assertEqual(cnpj, "33592510005547")
            ws = openpyxl.load_workbook(io.BytesIO(saida)).worksheets[0]
        self.assertEqual(ws["C31"].value, "33592510005547")
        self.assertTrue(str(ws["B31"].value).startswith("Cliente"))


if __name__ == '__main__':
    unittest.main()
