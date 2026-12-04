# -*- coding: utf-8 -*-
"""Campo 'Preço Líquido' da resposta no Coupa (bots/vale/mixins/resposta.py): achado pelo rótulo, porque o
custom_field_N muda de um perfil para outro. Recebe o mesmo valor do Preço por unidade; sem o campo, nada muda.
HTML do campo como veio no portal em dez/2026 (custom_field_2), lido num Chrome headless."""
import ast
import logging
import re
import sys
import unittest
from pathlib import Path
from urllib.parse import quote

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from selenium.webdriver.common.by import By

FONTE = RAIZ / 'bots' / 'vale' / 'mixins' / 'resposta.py'

PRECO_LIQUIDO = (
    '<div class="form_element"><label for="custom_field_2_8" class="group_label"><span class="required" aria-hidden="true">*'
    '</span>Preço Líquido</label><div class="inputFieldWrapper"><input type="text" size="30" autocomplete="off" '
    'id="custom_field_2_8" class="s-custom_field_2" name="custom_field_2" maxlength="255" aria-required="true" '
    'aria-describedby="custom_field_2_8_hint" aria-invalid="false" value=""><div class="fieldHelper s-fieldHelper">'
    '<div id="custom_field_2_8_hint" class="fieldHelper__item hint s-fieldHelperItem">É o valor do produto ou serviço '
    'antes da inclusão dos tributos sobre o consumo.</div></div></div></div>')
PRECO = ('<div class="form_element"><label for="price_amount_8" class="group_label">Preço por unidade</label>'
         '<div class="inputFieldWrapper"><input type="text" id="price_amount_8" class="s-price_amount_input"></div></div>')
ICMS = ('<div class="form_element"><label for="custom_field_3_8" class="group_label">ICMS %</label>'
        '<div class="inputFieldWrapper"><input type="text" id="custom_field_3_8" class="s-custom_field_3"></div></div>')
SEM_FOR = ('<div class="form_element"><label class="group_label">Preço líquido</label>'
           '<div class="inputFieldWrapper"><input type="text" id="x9" class="s-custom_field_1"></div></div>')


def linha(*campos):
    return '<div class="line s-itemsAndServicesLine">' + ''.join(campos) + '</div>'


def montar_robo():
    ns = {'logger': logging.getLogger('teste-preco-liquido'), 'By': By, 're': re}
    arvore = ast.parse(FONTE.read_text(encoding='utf-8'))
    nos = [n for c in arvore.body if isinstance(c, ast.ClassDef) for n in c.body
           if getattr(n, 'name', None) == '_input_preco_liquido']
    exec(compile(ast.Module(body=nos, type_ignores=[]), str(FONTE), 'exec'), ns)
    return type('Robo', (), {'_input_preco_liquido': ns['_input_preco_liquido']})()


class PrecoLiquidoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from selenium import webdriver
            ops = webdriver.ChromeOptions()
            ops.add_argument('--headless=new')
            cls.driver = webdriver.Chrome(options=ops)
        except Exception as e:
            raise unittest.SkipTest(f'Chrome headless indisponível: {e}')
        cls.robo = montar_robo()

    @classmethod
    def tearDownClass(cls):
        cls.driver.quit()

    def achar(self, html):
        self.driver.get('data:text/html;charset=utf-8,' + quote('<html><body>' + html + '</body></html>'))
        return self.robo._input_preco_liquido(self.driver.find_element(By.CSS_SELECTOR, 'div.s-itemsAndServicesLine'))

    def test_campo_novo_pelo_rotulo(self):   # custom_field_2, como veio em dez/2026
        el = self.achar(linha(PRECO, ICMS, PRECO_LIQUIDO))
        self.assertIsNotNone(el)
        self.assertEqual(el.get_attribute('id'), 'custom_field_2_8')

    def test_rotulo_sem_for_usa_o_input_ao_lado(self):
        el = self.achar(linha(PRECO, SEM_FOR))
        self.assertEqual(el.get_attribute('id'), 'x9')

    def test_sem_o_campo_nao_acha_nada(self):
        self.assertIsNone(self.achar(linha(PRECO, ICMS)))

    def test_ligacao_no_preenchimento(self):
        s = FONTE.read_text(encoding='utf-8')
        self.assertIn('self._preencher_campo_texto_verificado(inp_liq, preco_atual, "Preço Líquido")', s)
        self.assertIn("resultado['Preço Líquido'] = {", s)
        self.assertIn('cfs[0] == inp_preco_liquido', s)
        self.assertNotIn('Campo Preço Líquido (s-custom_field_1) limpo', s)


if __name__ == '__main__':
    unittest.main()
