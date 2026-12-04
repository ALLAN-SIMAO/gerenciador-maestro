"""NCM / Origem / ICMS vazios completados pelo Claude (nucleo/completar_fiscal.py)."""

import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import openpyxl  # noqa: E402

from nucleo import completar_fiscal as cf  # noqa: E402

AMBIENTE = {"ANTHROPIC_API_KEY": "teste", "COMPLETAR_FISCAL_IA": "1"}


class Resp:
    def __init__(self, status, corpo):
        self.status_code = status
        self._corpo = corpo
        self.text = json.dumps(corpo)

    def json(self):
        return self._corpo


class Http:
    def __init__(self, resposta):
        self.resposta = resposta
        self.pedidos = []

    def post(self, url, **kw):
        self.pedidos.append(kw)
        if isinstance(self.resposta, Exception):
            raise self.resposta
        return self.resposta


def claude(dados, status=200):
    return Resp(status, {"content": [{"type": "text", "text": json.dumps(dados)}]})


def fixo(ncm="84137090", origem="0", icms="17"):
    chamadas = []

    def f(produto):
        chamadas.append(produto)
        return {"ncm": ncm, "origem": origem, "icms": icms}
    f.chamadas = chamadas
    return f


@mock.patch.dict(os.environ, AMBIENTE)
class TestSugerir(unittest.TestCase):
    def setUp(self):
        cf._CACHE.clear()

    def test_valida_e_normaliza(self):
        http = Http(claude({"ncm": "8413.70.90", "origem": "2", "icms": 4.0}))
        self.assertEqual(cf.sugerir("Bomba centrifuga", http=http),
                         {"ncm": "84137090", "origem": "2", "icms": "4"})
        self.assertEqual(http.pedidos[0]["json"]["messages"][0]["content"], "Bomba centrifuga")

    def test_descarta_ncm_invalido_e_icms_fora(self):
        http = Http(claude({"ncm": "77001234", "origem": "0", "icms": 90}))
        self.assertEqual(cf.sugerir("x", http=http), {"ncm": "", "origem": "0", "icms": ""})

    def test_erro_da_api_nao_quebra(self):
        self.assertEqual(cf.sugerir("x", http=Http(claude({}, status=529)))["ncm"], "")
        self.assertEqual(cf.sugerir("y", http=Http(OSError("rede")))["ncm"], "")

    def test_cache(self):
        http = Http(claude({"ncm": "84137090", "origem": "0", "icms": 17}))
        cf.sugerir("Bomba", http=http)
        cf.sugerir("  bomba ", http=http)
        self.assertEqual(len(http.pedidos), 1)

    def test_desligado_sem_chave(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}):
            http = Http(claude({}))
            self.assertEqual(cf.sugerir("x", http=http)["ncm"], "")
            self.assertEqual(http.pedidos, [])


class TestCompletarItem(unittest.TestCase):
    def test_so_preenche_vazio(self):
        ncms, origens, icms = ["85234900"], [""], []
        f = fixo()
        feitos = cf.completar_item(0, "Pendrive", ncms, origens, icms, sugerir_fn=f)
        self.assertEqual((ncms, origens, icms), (["85234900"], ["0"], ["17"]))
        self.assertEqual(feitos, ["Origem", "ICMS"])

    def test_completo_nao_chama(self):
        f = fixo()
        self.assertEqual(cf.completar_item(0, "x", ["1"], ["0"], ["12"], sugerir_fn=f), [])
        self.assertEqual(f.chamadas, [])

    def test_estende_listas_curtas(self):
        ncms, origens, icms = [], [], []
        cf.completar_item(2, "x", ncms, origens, icms, sugerir_fn=fixo())
        self.assertEqual(ncms, ["", "", "84137090"])


def planilha(linhas):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "ORÇAMENTO"
    ws.append(["PRODUTO", "QUANTIDADE", "CUSTO", "D", "E", "F", "MARGEM", "H", "I", "J",
               "CÓDIGO HSE", "NCM", "ORIGEM", "ICMS %"])
    for produto, codigo, ncm, origem, icms in linhas:
        ws.append([produto, 1, 10, None, None, None, 45, None, None, None, codigo, ncm, origem, icms])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


@mock.patch.dict(os.environ, AMBIENTE)
class TestCompletarPlanilha(unittest.TestCase):
    def test_preenche_so_vazios_e_pula_codigo_hse(self):
        f = fixo()
        xlsx, n = cf.completar_planilha(planilha([
            ("Bomba", None, None, None, None),
            ("Cabo", None, "85444900", 0, 17),
            ("Já cadastrado", "12345", None, None, None),
            (None, None, None, None, None),
        ]), sugerir_fn=f)
        self.assertEqual(n, 3)
        self.assertEqual(f.chamadas, ["Bomba"])
        ws = openpyxl.load_workbook(io.BytesIO(xlsx))["ORÇAMENTO"]
        self.assertEqual([ws.cell(2, c).value for c in (12, 13, 14)], ["84137090", 0, 17.0])
        self.assertEqual([ws.cell(4, c).value for c in (12, 13, 14)], [None, None, None])

    def test_arquivo_invalido_volta_original(self):
        self.assertEqual(cf.completar_planilha(b"xlsx", sugerir_fn=fixo()), (b"xlsx", 0))

    def test_nada_a_preencher_volta_original(self):
        orig = planilha([("Cabo", None, "85444900", 0, 17)])
        self.assertEqual(cf.completar_planilha(orig, sugerir_fn=fixo()), (orig, 0))


if __name__ == "__main__":
    unittest.main()
