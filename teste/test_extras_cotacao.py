# -*- coding: utf-8 -*-
"""Campos CNPJ ENTREGA e DESCRIÇÕES da linha do COTAÇÕES.json (robôs da Vale e Vale Base Metals)."""
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from bots.itens import extras_cotacao as ex

ENDERECO = ('1123\n1123 | Guaíba:PRT:1001               \nPraia do Leste S/N            \n33592510005547\n'
            '23860-000 Mangaratiba               RJ   \nBrasil\nCódigo de localização: 1123')


class ExtrasCotacaoTest(unittest.TestCase):
    def test_cnpj_do_endereco(self):
        self.assertEqual(ex.cnpj_do_endereco(ENDERECO), '33592510005547')
        self.assertEqual(ex.cnpj_do_endereco('33931478/0002-75\n68514-971 Marabá PA'), '33931478000275')
        self.assertEqual(ex.cnpj_do_endereco('12.345.678/0001-90'), '12345678000190')
        self.assertEqual(ex.cnpj_do_endereco('23860-000 Mangaratiba RJ\nCódigo de localização: 1123'), '')
        self.assertEqual(ex.cnpj_do_endereco(None), '')

    def test_um_item(self):
        ev = {'itens': [{'item_num': 1, 'titulo': 'CADEIRA', 'descricao': 'PT || CADEIRA ESCRITORIO',
                         'texto_item': 'Nenhum', 'texto_compra': 'pt || cadeira escritorio',
                         'cnpj_entrega': '33592510005547'}]}
        self.assertEqual(ex.extras_json(ev), {
            'CNPJ ENTREGA': '33592510005547',
            'DESCRIÇÕES': 'TÍTULO: CADEIRA\nDESCRIÇÃO: PT || CADEIRA ESCRITORIO',
        })

    def test_varios_itens(self):
        ev = {'itens': [
            {'item_num': 1, 'titulo': 'A', 'descricao': 'DESC A', 'texto_item': 'ITEM A', 'texto_compra': '',
             'cnpj_entrega': '33592510005547'},
            {'item_num': 2, 'titulo': 'B', 'descricao': '', 'texto_item': '', 'texto_compra': 'COMPRA B',
             'cnpj_entrega': '33592510005547'},
        ]}
        extras = ex.extras_json(ev)
        self.assertEqual(extras['CNPJ ENTREGA'], '33592510005547')
        self.assertEqual(extras['DESCRIÇÕES'],
                         '(Item 1)\nTÍTULO: A\nDESCRIÇÃO: DESC A\nTEXTO DO ITEM: ITEM A\n\n'
                         '(Item 2)\nTÍTULO: B\nTEXTO DE COMPRA: COMPRA B')

    def test_sem_dados_nao_cria_campos(self):
        self.assertEqual(ex.extras_json({'itens': [{'item_num': 1, 'titulo': '', 'cnpj_entrega': ''}]}), {})
        self.assertEqual(ex.extras_json({}), {})

    def test_ligacao_nos_robos(self):
        for pasta in ('vale', 'vale_base_metais'):
            with self.subTest(pasta):
                pl = (RAIZ / 'bots' / pasta / 'mixins' / 'planilhas.py').read_text(encoding='utf-8')
                self.assertIn('extras_linhas[-1].update(extras_cotacao.extras_json(ev))', pl)
                ext = (RAIZ / 'bots' / pasta / 'mixins' / 'extracao.py').read_text(encoding='utf-8')
                self.assertIn('"cnpj_entrega": campos["cnpj"]', ext)


if __name__ == '__main__':
    unittest.main()
