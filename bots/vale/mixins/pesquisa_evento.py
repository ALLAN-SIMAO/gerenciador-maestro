# -*- coding: utf-8 -*-
"""Pesquisar evento: o usuário digita um ou vários números na tela do Coupa e o robô, para cada um,
pesquisa como o responder cotação pesquisa (Sourcing privado, cliente Vale / Vale Base Metals), entra no evento,
extrai os itens com a extração de sempre e gera o Word na pasta dos eventos do Coupa.

Serve aos dois robôs: CoupaScraper (Vale) e ValeScraper (Vale Base Metals). Os números chegam já validados
(nucleo/seguranca.eventos_coupa) pelo gerenciador.
"""
import logging
import time

from selenium.webdriver.common.by import By

logger = logging.getLogger("CoupaApp")

# Situação de cada evento na tela
ENCONTRADO = 'ok'
NAO_ENCONTRADO = 'nao_encontrado'
ENCERRADO = 'encerrado'
ERRO = 'erro'
PARADO = 'parado'


def link_do_evento(numero, links):
    """O link da tabela de resultados que é exatamente do evento. A busca do portal (e o XPath do responder, com
    contains) também traz números que só contêm o digitado (1234 acha 12345); na falta de um exato, nenhum."""
    numero = str(numero)
    for texto, href in links:
        texto = str(texto or '').strip()
        href = str(href or '')
        if texto == numero or f'/{numero}/' in f'{href}/' or href.endswith(f'={numero}'):
            return href
    return None


def resumo_pesquisa(resultados):
    """Texto final para o log da tela: um evento por linha."""
    linhas = []
    for r in resultados:
        if r['situacao'] == ENCONTRADO:
            linhas.append(f"✅ {r['evento']}: Word salvo em {r['word']}" if r.get('word')
                          else f"⚠️ {r['evento']}: itens extraídos, mas o Word não foi salvo")
        else:
            linhas.append(f"❌ {r['evento']}: {r['mensagem']}")
    return '\n'.join(linhas)


class PesquisaEventoMixin:
    # Ordem dos clientes no Sourcing privado: o robô da Base Metals procura primeiro lá
    CLIENTES_PESQUISA = ("Vale", "Vale Base Metals")
    CANAL_PROGRESSO = 'relatar_progresso_coupa'

    def _avisar_pesquisa(self, mensagem, **extra):
        logger.info(mensagem)
        try:
            self.sio.emit(self.CANAL_PROGRESSO, {'mensagem': mensagem, **extra})
        except Exception:
            pass

    def _links_resultado_pesquisa(self, numero):
        """(texto, href) dos links da tabela de resultados que citam o número."""
        xpath = (f"//td[contains(@class, 'coupaTable__cell')]//a[contains(text(), '{numero}') "
                 f"or contains(@href, '{numero}')]")
        links = []
        for a in self.driver.find_elements(By.XPATH, xpath):
            try:
                links.append((a.text, a.get_attribute('href')))
            except Exception:
                continue
        return links

    def _url_do_evento_pesquisado(self, numero):
        """Pesquisa no Sourcing privado do mesmo jeito do responder. Devolve (url, cliente) ou (None, None)."""
        url_sourcing = f"{self.BASE_SUPPLIER_URL}/quotes/private_events"
        try:
            self.driver.switch_to.default_content()
        except Exception:
            pass
        self.driver.get(url_sourcing)
        time.sleep(3)
        self._verificar_e_resolver_captcha()
        self.garantir_logado(url_sourcing)
        self._verificar_e_resolver_captcha()
        for cliente in self.CLIENTES_PESQUISA:
            self._selecionar_cliente_sourcing(cliente)
            if self._pesquisar_link_evento(numero) is None:
                self._avisar_pesquisa(f"🔎 Evento {numero} não apareceu no cliente '{cliente}'.")
                continue
            url = link_do_evento(numero, self._links_resultado_pesquisa(numero))
            if url:
                return url, cliente
            self._avisar_pesquisa(f"🔎 No cliente '{cliente}' só apareceram eventos parecidos com {numero}.")
        return None, None

    def _pesquisar_um_evento(self, numero):
        """Pesquisa e extrai. Devolve (resultado para a tela, dados extraídos ou None)."""
        url, cliente = self._url_do_evento_pesquisado(numero)
        if not url:
            return {'evento': numero, 'situacao': NAO_ENCONTRADO,
                    'mensagem': 'não encontrado no Sourcing (Vale nem Vale Base Metals)'}, None
        self._avisar_pesquisa(f"📄 Evento {numero} encontrado em '{cliente}'. Extraindo os itens...")
        # re_extrair: extrai mesmo se o robô já tiver o evento no banco dele
        dados = self.extrair_dados_do_evento(url, numero, re_extrair=True)
        if isinstance(dados, dict):
            return {'evento': numero, 'situacao': ENCONTRADO, 'cliente': cliente,
                    'itens': len(dados.get('itens') or []), 'mensagem': 'itens extraídos'}, dados
        if dados == "ENCERRADO":
            return {'evento': numero, 'situacao': ENCERRADO, 'cliente': cliente,
                    'mensagem': 'o evento já terminou no portal'}, None
        return {'evento': numero, 'situacao': ERRO, 'cliente': cliente,
                'mensagem': 'encontrado, mas os itens não puderam ser lidos (veja o log do robô)'}, None

    def pesquisar_eventos(self, numeros):
        """Pesquisa cada número, extrai e gera o Word de todos os encontrados. Evento que falha não para os outros."""
        numeros = [str(n) for n in (numeros or [])]
        self.oops_seguidos = 0
        if not isinstance(getattr(self, 'relatorio_email_stats', None), dict):
            self.relatorio_email_stats = {}   # a extração anota aqui os eventos sem itens
        resultados, extraidos = [], []
        self._avisar_pesquisa(f"🔎 Pesquisando {len(numeros)} evento(s): {', '.join(numeros)}", total=len(numeros))

        for i, numero in enumerate(numeros, 1):
            if self.solicitacao_parada:
                resultados.append({'evento': numero, 'situacao': PARADO, 'mensagem': 'pesquisa parada antes deste evento'})
                continue
            self._avisar_pesquisa(f"🔎 ({i}/{len(numeros)}) Pesquisando o evento {numero}...")
            try:
                resultado, dados = self._pesquisar_um_evento(numero)
            except Exception as e:
                logger.exception(f"Pesquisar evento {numero}")
                resultado, dados = {'evento': numero, 'situacao': ERRO, 'mensagem': f'erro: {e}'}, None
                try:
                    self.driver.switch_to.default_content()
                except Exception:
                    pass
            resultados.append(resultado)
            if dados:
                extraidos.append(dados)
            icone = '✅' if resultado['situacao'] == ENCONTRADO else '❌'
            self._avisar_pesquisa(f"{icone} Evento {numero}: {resultado['mensagem']}", atual=i)

        if extraidos:
            self._avisar_pesquisa(f"📝 Gerando o Word de {len(extraidos)} evento(s)...")
            anteriores = self.dados_processados_lote   # lote de uma extração interrompida não entra neste Word
            self.dados_processados_lote = extraidos
            try:
                words = self.gerar_word(atualizar_planilha=False) or {}
            except Exception as e:
                logger.exception("Pesquisar evento: gerar o Word")
                words = {}
                self._avisar_pesquisa(f"❌ Erro ao gerar o Word: {e}")
            finally:
                self.dados_processados_lote = anteriores
            for r in resultados:
                if r['situacao'] == ENCONTRADO:
                    r['word'] = words.get(r['evento'])
                    if not r['word']:
                        r['mensagem'] = 'itens extraídos, mas o Word não foi salvo (veja o log do robô)'

        resumo = resumo_pesquisa(resultados)
        for linha in resumo.splitlines():
            self._avisar_pesquisa(linha)
        ok = [r for r in resultados if r.get('word')]
        self.sio.emit('tarefa_concluida', {
            'evento': 'Pesquisa de eventos', 'portal': getattr(self, 'PORTAL', None),
            'sucesso': len(ok) == len(resultados),
            **({} if len(ok) == len(resultados) else {'erro': f'{len(resultados) - len(ok)} de {len(resultados)} evento(s) sem Word'}),
            'resultados': resultados, 'mensagem': resumo,
        })
        return resultados
