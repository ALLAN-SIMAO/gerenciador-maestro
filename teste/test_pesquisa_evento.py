# -*- coding: utf-8 -*-
"""Botão "Pesquisar evento" (tela do Coupa: Vale e Vale Base Metals): números digitados no navegador, comando no
gerenciador, pesquisa + extração + Word no robô. Evento não encontrado não derruba os outros."""
import os
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from test_fase0 import LOGGER
from test_fase4 import gerenciador
from test_fornecedores_ti import _resposta_ia

from nucleo import seguranca
from bots.vale.mixins import pesquisa_evento as P
from bots.itens.classificador_tecnologia import _CACHE_CLASSIFICACAO_TI


class EventosCoupaTest(unittest.TestCase):
    def test_um_numero(self):
        self.assertEqual(seguranca.eventos_coupa('317680'), ['317680'])
        self.assertEqual(seguranca.eventos_coupa('  317680 \n'), ['317680'])

    def test_varios_por_virgula_espaco_ponto_e_virgula_ou_linha(self):
        self.assertEqual(seguranca.eventos_coupa('317680, 317702 317703;317704\n317705,,'),
                         ['317680', '317702', '317703', '317704', '317705'])

    def test_repetido_vai_uma_vez_e_a_ordem_fica(self):
        self.assertEqual(seguranca.eventos_coupa('3, 1, 3, 2, 1'), ['3', '1', '2'])

    def test_aceita_lista(self):
        self.assertEqual(seguranca.eventos_coupa(['317680', ' 317702 ']), ['317680', '317702'])

    def test_vazio_e_recusado(self):
        for texto in (None, '', '  ,; ', []):
            with self.assertRaisesRegex(ValueError, 'ao menos um'):
                seguranca.eventos_coupa(texto)

    def test_so_digitos(self):
        # o número entra num XPath e na busca do portal: aspas, letras e símbolos não passam
        for texto in ("1' or '1'='1", '317680a', 'PE-45', '12.5', '<script>', '317680/2026', '-1'):
            with self.assertRaisesRegex(ValueError, 'inválido'):
                seguranca.eventos_coupa(texto)

    def test_numero_inválido_no_meio_recusa_tudo(self):
        with self.assertRaisesRegex(ValueError, 'abc'):
            seguranca.eventos_coupa('317680, abc, 317702')

    def test_limites(self):
        with self.assertRaisesRegex(ValueError, 'inválido'):
            seguranca.eventos_coupa('1' * 13)
        self.assertEqual(len(seguranca.eventos_coupa(' '.join(str(i) for i in range(30)))), 30)
        with self.assertRaisesRegex(ValueError, 'No máximo 30'):
            seguranca.eventos_coupa(' '.join(str(i) for i in range(31)))
        with self.assertRaisesRegex(ValueError, 'grande demais'):
            seguranca.eventos_coupa('1,' * 600)


class EncaminhamentoTest(unittest.TestCase):
    """comando_para_robo: 'pesquisar_eventos' validado e posto na fila de tarefas do robô certo."""

    def ns(self, **globais):
        base = dict(threading=threading, logger=LOGGER, bot_coupa=None, bot_vale=None, modo_resposta_ativo=False,
                    modo_resposta_pronto=True, cancelar_timer_inatividade_resposta=MagicMock(),
                    agendar_timer_inatividade_resposta=MagicMock(), seguranca=seguranca, ciclo_em_andamento=None)
        return gerenciador(extras={'comando_para_robo', 'pedido_repetido', 'MODOS_BLOQUEADOS_NO_MODO_RESPOSTA',
                                   'preparar_pesquisa_eventos', 'NOME_ROBO'}, **{**base, **globais})

    def robo(self):
        recebidos = []
        bot = SimpleNamespace(is_ready=True, thread_atual=None,
                              iniciar_tarefa=lambda modo, dados: recebidos.append((modo, dados)))
        return bot, recebidos

    def rodar(self, ns, dados, bot=None):
        with patch.object(LOGGER, 'handle'):
            ns['comando_para_robo'](dados)
            if bot is not None and bot.thread_atual is not None:
                bot.thread_atual.join(5)

    def recusas(self, ns):
        return [c.args[1] for c in ns['sio'].emit.call_args_list
                if c.args[0] == 'tarefa_concluida' and c.args[1].get('evento') == 'Comando pesquisar_eventos']

    def test_coupa_recebe_os_numeros_limpos(self):
        bot, recebidos = self.robo()
        ns = self.ns(bot_coupa=bot)
        self.rodar(ns, {'modo': 'pesquisar_eventos', 'portal': 'coupa', 'eventos': '317680, 317702 317680', 'x': 1}, bot)
        self.assertEqual(recebidos, [('pesquisar_eventos', {'modo': 'pesquisar_eventos', 'portal': 'coupa',
                                                             'eventos': ['317680', '317702']})])
        self.assertEqual(self.recusas(ns), [])

    def test_vale_base_metals_vai_para_o_robo_da_vale(self):
        coupa, recebidos_coupa = self.robo()
        vale, recebidos_vale = self.robo()
        ns = self.ns(bot_coupa=coupa, bot_vale=vale)
        self.rodar(ns, {'modo': 'pesquisar_eventos', 'portal': 'vale', 'eventos': '42'}, vale)
        self.assertEqual(recebidos_coupa, [])
        self.assertEqual(recebidos_vale[0][1]['eventos'], ['42'])

    def test_numero_invalido_e_recusado_sem_chegar_ao_robo(self):
        bot, recebidos = self.robo()
        ns = self.ns(bot_coupa=bot)
        self.rodar(ns, {'modo': 'pesquisar_eventos', 'portal': 'coupa', 'eventos': "1' or '1'='1"}, bot)
        self.assertEqual(recebidos, [])
        self.assertIsNone(bot.thread_atual)
        recusa, = self.recusas(ns)
        self.assertFalse(recusa['sucesso'])
        self.assertEqual(recusa['portal'], 'coupa')
        self.assertIn('inválido', recusa['erro'])

    def test_robo_desligado_ou_entrando_no_portal_recusa(self):
        ns = self.ns()
        self.rodar(ns, {'modo': 'pesquisar_eventos', 'portal': 'vale', 'eventos': '1'})
        self.assertIn('Ligue o robô', self.recusas(ns)[-1]['erro'])

        bot, recebidos = self.robo()
        bot.is_ready = False
        ns = self.ns(bot_coupa=bot)
        self.rodar(ns, {'modo': 'pesquisar_eventos', 'portal': 'coupa', 'eventos': '1'}, bot)
        self.assertEqual(recebidos, [])
        self.assertIn('entrando no portal', self.recusas(ns)[-1]['erro'])

    def test_ciclo_do_piloto_rodando_no_mesmo_robo_recusa(self):
        bot, recebidos = self.robo()
        ns = self.ns(bot_coupa=bot, ciclo_em_andamento='coupa')
        self.rodar(ns, {'modo': 'pesquisar_eventos', 'portal': 'coupa', 'eventos': '1'}, bot)
        self.assertEqual(recebidos, [])
        self.assertIn('ciclo automático', self.recusas(ns)[-1]['erro'])

    def test_modo_resposta_recusa(self):
        bot, recebidos = self.robo()
        ns = self.ns(bot_coupa=bot, modo_resposta_ativo=True)
        with patch.object(LOGGER, 'handle'):
            ns['comando_para_robo']({'modo': 'pesquisar_eventos', 'portal': 'coupa', 'eventos': '1'})
        self.assertIsNone(bot.thread_atual)
        self.assertIn('modo resposta', str(ns['sio'].emit.call_args_list))

    def test_espera_a_tarefa_do_robo_que_esta_rodando(self):
        ordem, liberar = [], threading.Event()

        def iniciar_tarefa(modo, dados):
            ordem.append(f'início {modo}')
            if modo == 'extrair':
                liberar.wait(5)
            ordem.append(f'fim {modo}')
        bot = SimpleNamespace(is_ready=True, thread_atual=None, iniciar_tarefa=iniciar_tarefa)
        ns = self.ns(bot_coupa=bot)
        with patch.object(LOGGER, 'handle'):
            ns['comando_para_robo']({'modo': 'extrair', 'portal': 'coupa'})
            ns['comando_para_robo']({'modo': 'pesquisar_eventos', 'portal': 'coupa', 'eventos': '1'})
            self.assertEqual(ordem, ['início extrair'])
            liberar.set()
            bot.thread_atual.join(5)
        self.assertEqual(ordem, ['início extrair', 'fim extrair', 'início pesquisar_eventos', 'fim pesquisar_eventos'])

    def test_mesma_pesquisa_repetida_roda_uma_vez(self):
        rodou, liberar = [], threading.Event()
        bot = SimpleNamespace(is_ready=True, thread_atual=None,
                              iniciar_tarefa=lambda modo, d: (rodou.append(d['eventos']), liberar.wait(5)))
        ns = self.ns(bot_coupa=bot)
        with patch.object(LOGGER, 'handle'):
            ns['comando_para_robo']({'modo': 'pesquisar_eventos', 'portal': 'coupa', 'eventos': '1 2'})
            ns['comando_para_robo']({'modo': 'pesquisar_eventos', 'portal': 'coupa', 'eventos': '1, 2'})
            liberar.set()
            bot.thread_atual.join(5)
        self.assertEqual(rodou, [['1', '2']])


class LinkDoEventoTest(unittest.TestCase):
    def test_so_o_numero_exato(self):
        links = [('3176801', 'https://x/quotes/private_events/3176801'),
                 ('317680', 'https://x/quotes/private_events/317680')]
        self.assertEqual(P.link_do_evento('317680', links), 'https://x/quotes/private_events/317680')

    def test_pelo_href_quando_o_texto_nao_bate(self):
        self.assertEqual(P.link_do_evento('317680', [('Ver', 'https://x/quotes/external_responses/317680/multi')]),
                         'https://x/quotes/external_responses/317680/multi')

    def test_so_parecido_nao_vale(self):
        self.assertIsNone(P.link_do_evento('31768', [('317680', 'https://x/quotes/private_events/317680')]))
        self.assertIsNone(P.link_do_evento('1', []))


class RoboFalso(P.PesquisaEventoMixin):
    """Só o que a pesquisa usa do robô: a tabela do Sourcing tem os eventos de `portal` por cliente."""
    PORTAL = 'coupa'
    BASE_SUPPLIER_URL = 'https://supplier'

    def __init__(self, portal, extraidos, words=None, erro_em=()):
        self.sio = MagicMock()
        self.driver = MagicMock()
        self.solicitacao_parada = False
        self.dados_processados_lote = ['lote antigo']
        self.portal, self.extraidos, self.erro_em = portal, extraidos, erro_em
        self.words = words
        self.cliente = None
        self.lotes_word = []

    def _verificar_e_resolver_captcha(self):
        pass

    def garantir_logado(self, url=None):
        pass

    def _selecionar_cliente_sourcing(self, cliente):
        self.cliente = cliente
        return True

    def _pesquisar_link_evento(self, numero):
        if numero in self.erro_em:
            raise RuntimeError('portal caiu')
        return object() if numero in self.portal.get(self.cliente, ()) else None

    def _links_resultado_pesquisa(self, numero):
        return [(numero, f'https://supplier/quotes/private_events/{numero}')]

    def extrair_dados_do_evento(self, url, num, re_extrair=False, **kw):
        assert re_extrair and url.endswith('/' + num)
        return self.extraidos.get(num)

    def gerar_word(self, atualizar_planilha=True):
        assert atualizar_planilha is False
        self.lotes_word.append([d['numero_evento'] for d in self.dados_processados_lote])
        if self.words is not None:
            return self.words
        return {d['numero_evento']: f'C:/eventos do coupa/Vencimento_{d["numero_evento"]}.docx'
                for d in self.dados_processados_lote}

    def conclusao(self):
        fim, = [c.args[1] for c in self.sio.emit.call_args_list if c.args[0] == 'tarefa_concluida']
        return fim


def evento(num):
    return {'numero_evento': num, 'itens': [{'descricao': 'X'}]}


class PesquisarEventosTest(unittest.TestCase):
    def rodar(self, bot, numeros):
        with patch.object(P.logger, 'handle'), patch.object(P.time, 'sleep'):
            return bot.pesquisar_eventos(numeros)

    def test_um_evento_achado_gera_o_word(self):
        bot = RoboFalso({'Vale': {'10'}}, {'10': evento('10')})
        r, = self.rodar(bot, ['10'])
        self.assertEqual((r['situacao'], r['cliente']), ('ok', 'Vale'))
        self.assertEqual(r['word'], 'C:/eventos do coupa/Vencimento_10.docx')
        self.assertEqual(bot.lotes_word, [['10']])
        self.assertEqual(bot.dados_processados_lote, ['lote antigo'])   # o lote de outra extração fica intacto
        fim = bot.conclusao()
        self.assertTrue(fim['sucesso'])
        self.assertEqual((fim['evento'], fim['portal']), ('Pesquisa de eventos', 'coupa'))
        self.assertIn('Vencimento_10.docx', fim['mensagem'])

    def test_varios_com_nao_encontrado_e_erro_sem_derrubar_os_outros(self):
        bot = RoboFalso({'Vale': {'10'}, 'Vale Base Metals': {'30'}},
                        {'10': evento('10'), '30': evento('30')}, erro_em=('20',))
        res = self.rodar(bot, ['10', '20', '99', '30'])
        self.assertEqual([r['situacao'] for r in res], ['ok', 'erro', 'nao_encontrado', 'ok'])
        self.assertEqual(res[3]['cliente'], 'Vale Base Metals')      # procurou no segundo cliente
        self.assertIn('portal caiu', res[1]['mensagem'])
        self.assertEqual(bot.lotes_word, [['10', '30']])              # um Word só para os achados
        fim = bot.conclusao()
        self.assertFalse(fim['sucesso'])
        self.assertIn('2 de 4', fim['erro'])
        self.assertIn('❌ 99: não encontrado', fim['mensagem'])
        # progresso na tela a cada evento, no canal do robô
        canais = {c.args[0] for c in bot.sio.emit.call_args_list}
        self.assertIn('relatar_progresso_coupa', canais)

    def test_ordem_dos_clientes_do_robo_da_base_metals(self):
        bot = RoboFalso({'Vale': {'10'}, 'Vale Base Metals': {'10'}}, {'10': evento('10')})
        bot.CLIENTES_PESQUISA = ('Vale Base Metals', 'Vale')
        r, = self.rodar(bot, ['10'])
        self.assertEqual(r['cliente'], 'Vale Base Metals')

    def test_encerrado_ou_sem_itens_nao_gera_word(self):
        bot = RoboFalso({'Vale': {'10', '11'}}, {'10': 'ENCERRADO', '11': 'SKIPPED'})
        res = self.rodar(bot, ['10', '11'])
        self.assertEqual([r['situacao'] for r in res], ['encerrado', 'erro'])
        self.assertEqual(bot.lotes_word, [])
        self.assertFalse(bot.conclusao()['sucesso'])

    def test_word_que_nao_salvou_aparece_na_tela(self):
        bot = RoboFalso({'Vale': {'10'}}, {'10': evento('10')}, words={})
        r, = self.rodar(bot, ['10'])
        self.assertIsNone(r['word'])
        self.assertIn('Word não foi salvo', r['mensagem'])
        self.assertFalse(bot.conclusao()['sucesso'])

    def test_parada_pula_os_que_faltam(self):
        bot = RoboFalso({'Vale': {'10', '11'}}, {'10': evento('10'), '11': evento('11')})
        original = bot.extrair_dados_do_evento

        def extrair_e_parar(url, num, **kw):
            bot.solicitacao_parada = True
            return original(url, num, **kw)
        bot.extrair_dados_do_evento = extrair_e_parar
        res = self.rodar(bot, ['10', '11'])
        self.assertEqual([r['situacao'] for r in res], ['ok', 'parado'])
        self.assertEqual(bot.lotes_word, [['10']])                   # o que já foi extraído vira Word


class WordDaPesquisaTest(unittest.TestCase):
    """gerar_word(atualizar_planilha=False): mesmo Word de sempre, sem planilha nem banco, e diz onde salvou."""

    def setUp(self):
        _CACHE_CLASSIFICACAO_TI.clear()
        self.pasta = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.pasta, ignore_errors=True)

    def _rodar(self, classe, atualizar_planilha):
        bot = classe.__new__(classe)
        bot.dados_processados_lote = [
            {"numero_evento": "2001", "req_num": "R1", "data_vencimento": "10/12/2026 - 10:00", "tipo_frete": "CIF",
             "itens": [{"item_num": "1", "titulo": "Não", "descricao": "VALVULA ESFERA INOX", "quantidade": "1",
                        "local_entrega": "VITORIA", "texto_item": "", "texto_compra": ""}]}]
        bot.ARQUIVO_MARCAS_BLOQUEADAS = os.path.join(self.pasta, "nao_existe.xlsx")
        bot.ARQUIVO_JSONL = os.path.join(self.pasta, "eventos.jsonl")
        bot.db_eventos = {}
        bot.PASTA_RELATORIOS = bot.PASTA_BLOQUEADOS = self.pasta
        bot.config = {}
        bot.extrair_dados_gemini = lambda texto: {"marca": "", "modelo": "", "part_number": ""}
        bot.encontrar_vendedor_similar = lambda it, d: None
        bot.atualizar_excel = MagicMock(return_value=True)
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-ant-test"}), \
                patch("bots.itens.classificador_tecnologia.requests.post", return_value=_resposta_ia(pertence=False)),                 patch('logging.Logger.handle'):
            words = bot.gerar_word(atualizar_planilha=atualizar_planilha)
        return bot, words

    def _conferir(self, classe):
        bot, words = self._rodar(classe, atualizar_planilha=False)
        self.assertEqual(list(words), ["2001"])
        self.assertTrue(os.path.isfile(words["2001"]))
        self.assertEqual(Path(words["2001"]).parent, Path(self.pasta))
        bot.atualizar_excel.assert_not_called()
        self.assertFalse(os.path.exists(bot.ARQUIVO_JSONL))
        self.assertEqual(bot.db_eventos, {})

        bot, words = self._rodar(classe, atualizar_planilha=True)   # extração normal: como antes
        bot.atualizar_excel.assert_called_once()
        self.assertIn("2001", bot.db_eventos)

    def test_coupa(self):
        from bots.vale import CoupaScraper
        self._conferir(CoupaScraper)

    def test_vale_base_metals(self):
        from bots.vale_base_metais import ValeScraper
        self._conferir(ValeScraper)


class RobosTemOComandoTest(unittest.TestCase):
    def test_os_dois_robos_pesquisam(self):
        from bots.vale import CoupaScraper
        from bots.vale_base_metais import ValeScraper
        for classe, portal, primeiro in ((CoupaScraper, 'coupa', 'Vale'), (ValeScraper, 'vale', 'Vale Base Metals')):
            bot = classe.__new__(classe)
            bot.sio = MagicMock()
            bot.pesquisar_eventos = MagicMock()
            bot.navegacao_aquecimento = MagicMock()
            with patch('logging.Logger.handle'):
                bot.iniciar_tarefa('pesquisar_eventos', {'eventos': ['1', '2']})
            bot.pesquisar_eventos.assert_called_once_with(['1', '2'])
            bot.navegacao_aquecimento.assert_not_called()   # vai direto ao Sourcing, como o responder
            self.assertEqual((classe.PORTAL, classe.CLIENTES_PESQUISA[0]), (portal, primeiro))


if __name__ == '__main__':
    unittest.main()
