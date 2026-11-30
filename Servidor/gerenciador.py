import json
from datetime import datetime, timezone

from Servidor.dados import Dados
from Servidor.dispositivos import Dispositivos, ErroRequisicao


class Gerenciador:
    def __init__(self, caminho_csv="dados.csv", timeout_disponibilidade_s=60):
        self.dispositivos = Dispositivos(timeout_disponibilidade_s)
        self.dados = Dados(caminho_csv)
        self._observadores_transmissao = []

    def adicionar_observador_transmissao(self, observador):
        self._observadores_transmissao.append(observador)

    def identificar(self, dados):
        dispositivo, criado = self.dispositivos.registrar(dados)
        return self.dispositivos.configuracao(dispositivo), criado

    def listar_dispositivos(self):
        return self.dispositivos.listar()

    def listar_dispositivos_para_interface(self):
        return self.dispositivos.listar_para_administracao()

    def obter_configuracoes(self, esp_id):
        return self.dispositivos.configuracao(self.dispositivos.obter(esp_id))

    def configurar_dispositivo_pelo_servidor(
        self, esp_id, apelido, coordenadas, slots, intervalo_transmissao_ms
    ):
        dispositivo = self.dispositivos.configurar_pelo_servidor(
            esp_id, apelido, coordenadas, slots, intervalo_transmissao_ms
        )
        return self.dispositivos.configuracao(dispositivo)

    def receber_dados(self, esp_id, dados_recebidos):
        dispositivo = self.dispositivos.snapshot(esp_id)
        if not isinstance(dados_recebidos, dict):
            raise ErroRequisicao("O corpo da requisição deve ser um objeto JSON.")

        timestamp = dados_recebidos.get("timestamp")
        if "dados" in dados_recebidos:
            leituras = dados_recebidos["dados"]
        else:
            leituras = {
                slot: valor
                for slot, valor in dados_recebidos.items()
                if slot != "timestamp"
            }
        if not isinstance(leituras, dict):
            raise ErroRequisicao("O campo 'dados' deve ser um objeto slot-valor.")
        if not leituras:
            raise ErroRequisicao("A transmissão deve conter ao menos uma leitura.")

        instante = self._validar_timestamp(timestamp)
        registros = []
        for slot, valor in leituras.items():
            slot = str(slot)
            if slot not in dispositivo["slots"]:
                raise ErroRequisicao(f"O slot '{slot}' não está configurado.")
            sensor_config = dispositivo["slots"][slot]
            sensor = (
                sensor_config["sensor"]
                if isinstance(sensor_config, dict)
                else sensor_config
            )
            try:
                json.dumps(valor, ensure_ascii=False, allow_nan=False)
                json.dumps(dispositivo["coordenadas"], ensure_ascii=False, allow_nan=False)
            except (TypeError, ValueError) as erro:
                raise ErroRequisicao(
                    "Leituras e coordenadas devem conter apenas valores JSON válidos."
                ) from erro
            registros.append(
                {
                    "timestamp": instante,
                    "dispositivo_id": dispositivo["id"],
                    "ip": dispositivo["ip"],
                    "apelido": dispositivo["apelido"],
                    "sensor": sensor,
                    "slot": slot,
                    "valor": valor,
                    "coordenadas": dispositivo["coordenadas"],
                }
            )

        self.dados.registrar(registros)
        self.dispositivos.registrar_disponibilidade(esp_id)
        for observador in tuple(self._observadores_transmissao):
            observador(registros)
        return {"mensagem": "Dados recebidos e armazenados.", "quantidade": len(registros)}

    def registrar_disponibilidade(self, esp_id):
        dispositivo = self.dispositivos.registrar_disponibilidade(esp_id)
        return self.dispositivos.configuracao(dispositivo)

    def consultar_disponibilidade(self, esp_id):
        configuracao = self.obter_configuracoes(esp_id)
        return {
            "id": configuracao["id"],
            "ip": configuracao["ip"],
            "disponivel": configuracao["disponivel"],
            "ultima_atividade": configuracao["ultima_atividade"],
        }

    def listar_dados(self, sensor=None, dispositivo_id=None):
        return self.dados.listar(sensor=sensor, dispositivo_id=dispositivo_id)

    @staticmethod
    def _validar_timestamp(timestamp):
        if timestamp is None:
            return datetime.now(timezone.utc).isoformat()
        if not isinstance(timestamp, str):
            raise ErroRequisicao("O campo 'timestamp' deve ser uma data em formato ISO-8601.")
        try:
            instante = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError as erro:
            raise ErroRequisicao(
                "O campo 'timestamp' deve ser uma data em formato ISO-8601."
            ) from erro
        if instante.tzinfo is None:
            instante = instante.replace(tzinfo=timezone.utc)
        return instante.isoformat()
