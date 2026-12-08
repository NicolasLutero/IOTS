import csv
import tempfile
import unittest
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from Servidor.app import create_app
from Servidor.interface_tkinter import InterfaceServidor, calcular_pixel_heatmap


class TabelaFalsa:
    def __init__(self):
        self.linhas = []
        self.proximo_id = 0

    def insert(self, _pai, posicao, values):
        self.proximo_id += 1
        iid = str(self.proximo_id)
        if posicao == 0:
            self.linhas.insert(0, (iid, values))
        else:
            self.linhas.append((iid, values))
        return iid

    def get_children(self):
        return tuple(iid for iid, _ in self.linhas)

    def delete(self, iid):
        self.linhas = [(chave, linha) for chave, linha in self.linhas if chave != iid]

    def winfo_height(self):
        return 1

    def see(self, iid):
        self.ultima_linha = iid


class TestFluxosServidor(unittest.TestCase):
    def setUp(self):
        self.diretorio = tempfile.TemporaryDirectory()
        self.csv_path = Path(self.diretorio.name) / "leituras.csv"
        self.app = create_app(
            {
                "TESTING": True,
                "DADOS_CSV": self.csv_path,
                "DEVICE_TIMEOUT_SECONDS": 30,
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.diretorio.cleanup()

    def test_pagina_web_do_simulador_e_disponivel_no_celular(self):
        resposta_raiz = self.client.get("/")
        resposta_simulador = self.client.get("/simulador")

        self.assertEqual(resposta_raiz.status_code, 200)
        self.assertEqual(resposta_simulador.status_code, 200)
        self.assertIn("Identificar dispositivo".encode(), resposta_raiz.data)
        self.assertIn("Valor a enviar".encode(), resposta_raiz.data)
        self.assertIn("/api/esp/".encode(), resposta_raiz.data)
        self.assertNotIn("coord-x".encode(), resposta_raiz.data)
        self.assertNotIn("Adicionar sensor".encode(), resposta_raiz.data)
        self.assertIn("cicloDeTransmissao".encode(), resposta_raiz.data)
        self.assertIn("setTimeout".encode(), resposta_raiz.data)

    def configurar(
        self, esp_id, apelido="", coordenadas=None, slots=None, intervalo=1000
    ):
        return self.app.extensions["gerenciador"].configurar_dispositivo_pelo_servidor(
            esp_id,
            apelido,
            coordenadas or {"x": 0.0, "y": 0.0},
            slots or {},
            intervalo,
        )

    def cadastrar(self, ip="192.168.1.20"):
        resposta = self.client.post("/api/esp/identificar", json={"ip": ip})
        self.assertEqual(resposta.status_code, 201)
        return resposta.get_json()["id"]

    def test_fluxo_completo_de_identificacao_configuracao_e_coleta(self):
        identificar = self.client.post(
            "/api/esp/identificar", json={"ip": "192.168.1.20"}
        )
        self.assertEqual(identificar.status_code, 201)
        esp_id = identificar.get_json()["id"]

        self.configurar(
            esp_id,
            "corredor norte",
            {"x": 12.5, "y": 8},
            {"A0": "temperatura", "D1": {"sensor": "umidade"}},
            2500,
        )

        configuracao_esp = self.client.get(
            f"/api/esp/{esp_id}/configuracoes"
        ).get_json()
        self.assertEqual(configuracao_esp["intervalo_transmissao_ms"], 2500)
        self.assertEqual(configuracao_esp["slots"]["D1"]["sensor"], "umidade")
        self.assertNotIn("coord", configuracao_esp)

        disponibilidade = self.client.post(
            f"/api/esp/{esp_id}/disponibilidade"
        )
        self.assertEqual(disponibilidade.status_code, 200)
        self.assertTrue(disponibilidade.get_json()["disponivel"])

        transmissao = self.client.post(
            f"/api/esp/{esp_id}/transmissao",
            json={
                "timestamp": "2026-11-13T04:20:00Z",
                "dados": {"A0": 23.75, "D1": {"percentual": 58}},
            },
        )
        self.assertEqual(transmissao.status_code, 200)
        self.assertEqual(transmissao.get_json()["quantidade"], 2)

        resposta_dados = self.client.get("/api/dados")
        self.assertEqual(resposta_dados.status_code, 200)
        registros = resposta_dados.get_json()["dados"]
        self.assertNotIn("coordenadas", registros[0])
        self.assertEqual([r["sensor"] for r in registros], ["temperatura", "umidade"])
        self.assertEqual(registros[0]["valor"], 23.75)
        self.assertEqual(registros[1]["valor"], {"percentual": 58})

        self.assertTrue(self.csv_path.exists())
        with self.csv_path.open(newline="", encoding="utf-8") as arquivo:
            linhas_csv = list(csv.DictReader(arquivo))
        self.assertEqual(len(linhas_csv), 2)
        dados_pandas = pd.read_csv(self.csv_path)
        self.assertEqual(list(dados_pandas["sensor"]), ["temperatura", "umidade"])
        self.assertEqual(int(dados_pandas.iloc[0]["dispositivo_id"]), esp_id)
        self.assertEqual(dados_pandas.iloc[0]["coordenadas"], '{"x": 12.5, "y": 8}')

    def test_rota_de_erro_do_esp_registra_mensagem_no_terminal(self):
        with self.assertLogs(self.app.logger, level="ERROR") as registros:
            resposta = self.client.post(
                "/api/esp/erro",
                json={
                    "ip": "192.168.1.20",
                    "mensagem": "Falha na leitura do DHT11",
                },
            )

        self.assertEqual(resposta.status_code, 200)
        self.assertIn("Erro registrado", resposta.get_json()["mensagem"])
        self.assertIn("id=nao identificado", registros.output[0])
        self.assertIn("192.168.1.20", registros.output[0])
        self.assertIn("Falha na leitura do DHT11", registros.output[0])

    def test_rota_de_erro_valida_a_mensagem(self):
        resposta = self.client.post(
            "/api/esp/erro",
            json={"ip": "192.168.1.20", "mensagem": "x" * 501},
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("erro", resposta.get_json())

    def test_marcador_91_pode_ser_armazenado_como_leitura(self):
        esp_id = self.cadastrar()
        self.configurar(esp_id, slots={"A0": "Umidade"})

        resposta = self.client.post(
            f"/api/esp/{esp_id}/transmissao",
            json={"A0": 91},
        )

        self.assertEqual(resposta.status_code, 200)
        registro = self.client.get(
            f"/api/dados?dispositivo_id={esp_id}"
        ).get_json()["dados"][0]
        self.assertEqual(registro["slot"], "A0")
        self.assertEqual(registro["valor"], 91)

    def test_dados_persistem_entre_instancias_e_podem_ser_filtrados(self):
        esp_id = self.cadastrar()
        self.configurar(
            esp_id,
            slots={"0": "temperatura", "1": "umidade"},
        )
        self.client.post(
            f"/api/esp/{esp_id}/transmissao",
            json={"0": 20, "1": 60},
        )

        filtrados = self.client.get("/api/dados?sensor=umidade").get_json()
        self.assertEqual(filtrados["quantidade"], 1)
        self.assertEqual(filtrados["dados"][0]["valor"], 60)

        nova_app = create_app(
            {"TESTING": True, "DADOS_CSV": self.csv_path}
        )
        resposta = nova_app.test_client().get(
            f"/api/dados?dispositivo_id={esp_id}"
        )
        self.assertEqual(resposta.get_json()["quantidade"], 2)

    def test_transmissao_com_slot_invalido_nao_armazena_leituras_parciais(self):
        esp_id = self.cadastrar()
        self.configurar(esp_id, slots={"0": "temperatura"})

        resposta = self.client.post(
            f"/api/esp/{esp_id}/transmissao",
            json={"0": 20, "inexistente": 30},
        )
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(self.client.get("/api/dados").get_json()["quantidade"], 0)
        self.assertFalse(self.csv_path.exists())

    def test_validacao_de_configuracao_e_dispositivo_inexistente(self):
        esp_id = self.cadastrar()
        self.configurar(esp_id, apelido="config original")
        gerenciador = self.app.extensions["gerenciador"]
        with self.assertRaises(ValueError):
            gerenciador.configurar_dispositivo_pelo_servidor(
                esp_id, "alteracao invalida", {"x": 1, "y": 2}, {}, 0
            )
        self.assertEqual(
            self.client.get(f"/api/esp/{esp_id}/configuracoes").get_json()["apelido"],
            "config original",
        )
        self.assertEqual(
            self.client.get("/api/esp/999/configuracoes").status_code, 404
        )
        self.assertEqual(
            self.client.post("/api/esp/identificar", json={}).status_code, 400
        )
        self.assertEqual(
            self.client.patch(
                f"/api/esp/{esp_id}/configuracoes",
                json={"slots": {"0": "temperatura"}},
            ).status_code,
            405,
        )
        self.assertEqual(
            self.client.post(
                "/api/esp/identificar",
                json={"ip": "192.168.1.30", "coord": {"x": 2, "y": 3}},
            ).status_code,
            400,
        )

    def test_coordenadas_somente_sao_definidas_no_servidor_e_nao_saem_nas_rotas(self):
        esp_id = self.cadastrar()
        self.configurar(
            esp_id,
            coordenadas={"x": 5, "y": 9},
            slots={"A0": "temperatura"},
        )

        configuracoes = self.client.get(
            f"/api/esp/{esp_id}/configuracoes"
        ).get_json()
        dispositivos = self.client.get("/api/dispositivos").get_json()
        self.client.post(
            f"/api/esp/{esp_id}/transmissao", json={"A0": 22.5}
        )
        dados = self.client.get("/api/dados").get_json()["dados"]

        self.assertNotIn("coord", configuracoes)
        self.assertNotIn("coordenadas", configuracoes)
        self.assertNotIn("coordenadas", dispositivos["dispositivos"][0])
        self.assertNotIn("coordenadas", dados[0])
        self.assertEqual(
            self.app.extensions["gerenciador"]
            .listar_dispositivos_para_interface()[0]["coordenadas"],
            {"x": 5, "y": 9},
        )
        self.assertTrue(self.csv_path.is_file())

    def test_selecao_de_slots_e_sensores_na_interface_administrativa(self):
        slots = {}
        for slot, sensor in (
            ("A0", "Temperatura"),
            ("A1", "Umidade"),
            ("A2", "Temperatura"),
            ("A3", "Umidade"),
        ):
            slots = InterfaceServidor._validar_slot(slots, slot, sensor)

        self.assertEqual(
            slots,
            {
                "A0": "Temperatura",
                "A1": "Umidade",
                "A2": "Temperatura",
                "A3": "Umidade",
            },
        )
        self.assertEqual(
            InterfaceServidor._validar_slot(slots, "A0", "Umidade")["A0"],
            "Umidade",
        )
        with self.assertRaises(ValueError):
            InterfaceServidor._validar_slot(slots, "A4", "Temperatura")
        with self.assertRaises(ValueError):
            InterfaceServidor._validar_slot({}, "A0", "Pressão")
        with self.assertRaises(ValueError):
            InterfaceServidor._validar_slot({**slots, "A4": "Umidade"}, "A5", "Umidade")
        self.assertEqual(InterfaceServidor._numero_coordenada("2.5", "X"), 2.5)
        with self.assertRaises(ValueError):
            InterfaceServidor._numero_coordenada("NaN", "Y")

    def test_transmissoes_sao_publicadas_para_o_log_da_interface(self):
        esp_id = self.cadastrar()
        self.configurar(
            esp_id,
            apelido="bancada",
            slots={"A0": "Temperatura", "A1": "Umidade"},
        )
        recebidos = []
        self.app.extensions["gerenciador"].adicionar_observador_transmissao(
            recebidos.extend
        )

        resposta = self.client.post(
            f"/api/esp/{esp_id}/transmissao",
            json={"A0": 22.5, "A1": 60},
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(recebidos), 2)
        self.assertEqual(
            [(registro["sensor"], registro["valor"]) for registro in recebidos],
            [("Temperatura", 22.5), ("Umidade", 60)],
        )
        self.assertTrue(all(registro["apelido"] == "bancada" for registro in recebidos))

    def test_log_mostra_mais_recente_no_topo_e_descarta_as_antigas(self):
        interface = InterfaceServidor.__new__(InterfaceServidor)
        interface.log_tabela = TabelaFalsa()
        interface._maximo_linhas_log = 4
        interface._leituras_mapa = {}
        interface._historico_log = deque(maxlen=2000)
        interface.tipo_sensor_mapa_var = SimpleNamespace(get=lambda: "Temperatura")
        interface._atualizar_heatmap = lambda: None

        for numero in range(20):
            interface._adicionar_linha_log(
                {
                    "timestamp": f"2026-11-23T10:00:{numero:02d}+00:00",
                    "dispositivo_id": 1,
                    "apelido": "teste",
                    "sensor": "Temperatura",
                    "slot": "A0",
                    "valor": numero,
                }
            )

        self.assertEqual(len(interface.log_tabela.get_children()), 4)
        self.assertEqual(
            [linha[1][-1] for linha in interface.log_tabela.linhas],
            [19, 18, 17, 16],
        )

    def test_log_filtra_e_atualiza_ao_mudar_tipo_de_sensor(self):
        interface = InterfaceServidor.__new__(InterfaceServidor)
        interface.log_tabela = TabelaFalsa()
        interface._maximo_linhas_log = 4
        interface._leituras_mapa = {}
        interface._historico_log = deque(maxlen=2000)
        interface.tipo_sensor_mapa_var = SimpleNamespace(
            valor="Temperatura", get=lambda: interface.tipo_sensor_mapa_var.valor
        )
        interface._atualizar_heatmap = lambda: None

        for sensor, valor in (
            ("Temperatura", 20),
            ("Umidade", 55),
            ("Temperatura", 21),
            ("Umidade", 60),
        ):
            interface._adicionar_linha_log(
                {
                    "timestamp": "2026-11-23T12:00:00+00:00",
                    "dispositivo_id": 1,
                    "apelido": "teste",
                    "sensor": sensor,
                    "slot": "A0",
                    "valor": valor,
                }
            )

        self.assertEqual(
            [linha[1][2] for linha in interface.log_tabela.linhas],
            ["Temperatura", "Temperatura"],
        )
        interface.tipo_sensor_mapa_var.valor = "Umidade"
        interface._tipo_sensor_alterado()
        self.assertEqual(
            [linha[1][2] for linha in interface.log_tabela.linhas],
            ["Umidade", "Umidade"],
        )
        self.assertEqual(
            [linha[1][-1] for linha in interface.log_tabela.linhas],
            [60, 55],
        )

    def test_heatmap_interpola_cores_e_escurece_com_distancia(self):
        self.assertEqual(calcular_pixel_heatmap(5, 5, []), (0, 0, 0))
        self.assertEqual(
            calcular_pixel_heatmap(5, 5, [(5, 5, 0)]),
            (0, 0, 255),
        )
        self.assertEqual(
            calcular_pixel_heatmap(5, 5, [(5, 5, 100)]),
            (255, 0, 0),
        )
        meio = calcular_pixel_heatmap(5, 5, [(5, 5, 50)])
        self.assertGreater(meio[1], 240)
        self.assertLess(
            calcular_pixel_heatmap(15, 5, [(5, 5, 50)])[1],
            meio[1],
        )

    def test_heatmap_considera_apenas_o_tipo_de_sensor_selecionado(self):
        interface = InterfaceServidor.__new__(InterfaceServidor)
        interface.tipo_sensor_mapa_var = SimpleNamespace(get=lambda: "Umidade")
        interface._leituras_mapa = {
            (1, "A0"): {
                "sensor": "Temperatura",
                "coordenadas": {"x": 10, "y": 20},
                "valor": 22,
            },
            (2, "A1"): {
                "sensor": "Umidade",
                "coordenadas": {"x": 50, "y": 30},
                "valor": 60,
            },
        }

        self.assertEqual(
            interface._sensores_do_tipo_selecionado(),
            [(50, 30, 60.0)],
        )

    def test_identificacao_repetida_reutiliza_dispositivo(self):
        esp_id = self.cadastrar()
        self.configurar(esp_id, apelido="sensor principal")

        resposta = self.client.post(
            "/api/esp/identificar", json={"ip": "192.168.1.20"}
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.get_json()["id"], esp_id)
        self.assertEqual(resposta.get_json()["apelido"], "sensor principal")
        self.assertEqual(
            len(self.client.get("/api/dispositivos").get_json()["dispositivos"]), 1
        )

    def test_disponibilidade_expira_apos_timeout(self):
        esp_id = self.cadastrar()
        dispositivo = self.app.extensions["gerenciador"].dispositivos.obter(esp_id)
        dispositivo.ultima_atividade = datetime.now(timezone.utc) - timedelta(
            seconds=31
        )

        resposta = self.client.get(f"/api/esp/{esp_id}/disponibilidade")
        self.assertEqual(resposta.status_code, 200)
        self.assertFalse(resposta.get_json()["disponivel"])

    def test_transmissao_renova_disponibilidade_e_filtros_invalidos_retornam_400(self):
        esp_id = self.cadastrar()
        self.configurar(esp_id, slots={"0": "temperatura"})
        dispositivo = self.app.extensions["gerenciador"].dispositivos.obter(esp_id)
        dispositivo.ultima_atividade = datetime.now(timezone.utc) - timedelta(
            seconds=31
        )

        transmissao = self.client.post(
            f"/api/esp/{esp_id}/transmissao", json={"0": 21}
        )
        self.assertEqual(transmissao.status_code, 200)
        self.assertTrue(
            self.client.get(
                f"/api/esp/{esp_id}/disponibilidade"
            ).get_json()["disponivel"]
        )
        filtro_invalido = self.client.get("/api/dados?dispositivo_id=abc")
        self.assertEqual(filtro_invalido.status_code, 400)
        self.assertIn("erro", filtro_invalido.get_json())


if __name__ == "__main__":
    unittest.main()
