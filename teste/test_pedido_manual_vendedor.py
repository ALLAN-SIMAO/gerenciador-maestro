# -*- coding: utf-8 -*-
import unittest
from unittest.mock import patch

from nucleo.planilha_manager import PlanilhaManager


class PedidoManualVendedorTest(unittest.TestCase):
    """Pedido manual da Planilha Vale: vendedor e requisitante em colunas separadas."""

    def _registrar(self, pedido):
        pm = PlanilhaManager()
        with patch.object(pm, 'iniciar'), patch.object(pm, 'salvar', return_value=True):
            self.assertTrue(pm.adicionar_linhas_pedidos('PEDIDO', [pedido]))
        return pm.pedidos['PEDIDOS'][-1]

    def test_vendedor_e_requisitante(self):
        linha = self._registrar({'pedido': '450001', 'vendedor_pedido': 'ANA', 'vendedor': 'João Requisitante',
                                 'itens': [{'texto': 'Cabo', 'prazo': '10/12/2026', 'email': 'j@vale.com'}]})
        self.assertEqual(linha['VENDEDOR'], 'ANA')
        self.assertEqual(linha['REQUISITANTE '], 'João Requisitante')
        chaves = list(linha)
        self.assertLess(chaves.index('VENDEDOR'), chaves.index('REQUISITANTE '))

    def test_tela_antiga_sem_vendedor(self):
        linha = self._registrar({'pedido': '450002', 'vendedor': 'Maria',
                                 'itens': [{'texto': 'Fio', 'prazo': '', 'email': ''}]})
        self.assertEqual(linha['VENDEDOR'], '')
        self.assertEqual(linha['REQUISITANTE '], 'Maria')


if __name__ == '__main__':
    unittest.main()
