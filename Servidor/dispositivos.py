import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import RLock


class ErroRequisicao(ValueError):
    """Erro de validação de dados enviados à API."""


@dataclass
class Dispositivo:
    id: int
    ip: str
    apelido: str = ""
    coordenadas: object = None
    slots: dict = field(default_factory=dict)
    intervalo_transmissao_ms: int = 1000
    ultima_atividade: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class Dispositivos:
    def __init__(self, timeout_disponibilidade_s=60):
        self.dispositivos = {}
        self.ids_por_ip = {}
        self.timeout_disponibilidade_s = timeout_disponibilidade_s
        self._lock = RLock()

    def registrar(self, dados):
        if not isinstance(dados, dict):
            raise ErroRequisicao("O corpo da requisição deve ser um objeto JSON.")
        campos_nao_permitidos = set(dados) - {"ip"}
        if campos_nao_permitidos:
            raise ErroRequisicao(
                "A identificação aceita apenas o campo 'ip'; as configurações "
                "são definidas pelo servidor."
            )
        ip = dados.get("ip")
        if not isinstance(ip, str) or not ip.strip():
            raise ErroRequisicao("O campo 'ip' é obrigatório e deve ser texto.")
        ip = ip.strip()

        with self._lock:
            if ip in self.ids_por_ip:
                dispositivo = self.dispositivos[self.ids_por_ip[ip]]
                dispositivo.ultima_atividade = datetime.now(timezone.utc)
                return dispositivo, False

            dispositivo = Dispositivo(
                id=max(self.dispositivos, default=0) + 1,
                ip=ip,
            )
            self.dispositivos[dispositivo.id] = dispositivo
            self.ids_por_ip[ip] = dispositivo.id
            return dispositivo, True

    def obter(self, esp_id):
        with self._lock:
            dispositivo = self.dispositivos.get(esp_id)
            if dispositivo is None:
                raise KeyError(esp_id)
            return dispositivo

    def configurar_pelo_servidor(
        self, esp_id, apelido, coordenadas, slots, intervalo_transmissao_ms
    ):
        with self._lock:
            dispositivo = self.obter(esp_id)
            if not isinstance(apelido, str):
                raise ErroRequisicao("O apelido deve ser texto.")
            coordenadas = self._validar_coordenadas(coordenadas)
            if not isinstance(coordenadas, dict) or not {"x", "y"} <= set(coordenadas):
                raise ErroRequisicao("As coordenadas devem informar os valores x e y.")
            slots = self._validar_slots(slots)
            intervalo = self._validar_intervalo(intervalo_transmissao_ms)
            dispositivo.apelido = apelido
            dispositivo.coordenadas = coordenadas
            dispositivo.slots = slots
            dispositivo.intervalo_transmissao_ms = intervalo
            return dispositivo

    def registrar_disponibilidade(self, esp_id):
        with self._lock:
            dispositivo = self.obter(esp_id)
            dispositivo.ultima_atividade = datetime.now(timezone.utc)
            return dispositivo

    def snapshot(self, esp_id):
        with self._lock:
            dispositivo = self.obter(esp_id)
            return {
                "id": dispositivo.id,
                "ip": dispositivo.ip,
                "apelido": dispositivo.apelido,
                "coordenadas": dispositivo.coordenadas,
                "slots": {
                    slot: dict(sensor) if isinstance(sensor, dict) else sensor
                    for slot, sensor in dispositivo.slots.items()
                },
            }

    def esta_disponivel(self, dispositivo, agora=None):
        with self._lock:
            agora = agora or datetime.now(timezone.utc)
            return (agora - dispositivo.ultima_atividade).total_seconds() <= (
                self.timeout_disponibilidade_s
            )

    def listar(self):
        with self._lock:
            return [self.configuracao(d) for d in self.dispositivos.values()]

    def configuracao(self, dispositivo):
        with self._lock:
            return {
                "id": dispositivo.id,
                "ip": dispositivo.ip,
                "apelido": dispositivo.apelido,
                "slots": dict(dispositivo.slots),
                "intervalo_transmissao_ms": dispositivo.intervalo_transmissao_ms,
                "disponivel": self.esta_disponivel(dispositivo),
                "ultima_atividade": dispositivo.ultima_atividade.isoformat(),
            }

    def informacoes_administrativas(self, dispositivo):
        with self._lock:
            return {
                **self.configuracao(dispositivo),
                "coordenadas": dispositivo.coordenadas,
            }

    def listar_para_administracao(self):
        with self._lock:
            return [
                self.informacoes_administrativas(dispositivo)
                for dispositivo in self.dispositivos.values()
            ]

    @staticmethod
    def _validar_slots(slots):
        if not isinstance(slots, dict):
            raise ErroRequisicao("O campo 'slots' deve ser um objeto slot-sensor.")
        resultado = {}
        for slot, sensor in slots.items():
            if not isinstance(slot, str) or not slot.strip():
                raise ErroRequisicao("Cada slot deve ter um identificador não vazio.")
            if isinstance(sensor, dict):
                nome_sensor = sensor.get("sensor")
                if not isinstance(nome_sensor, str) or not nome_sensor.strip():
                    raise ErroRequisicao(
                        f"O slot '{slot}' deve identificar um sensor em 'sensor'."
                    )
                resultado[slot] = dict(sensor)
                resultado[slot]["sensor"] = nome_sensor.strip()
            elif isinstance(sensor, str) and sensor.strip():
                resultado[slot] = sensor.strip()
            else:
                raise ErroRequisicao(
                    f"O sensor associado ao slot '{slot}' deve ser texto ou objeto."
                )
        return resultado

    @staticmethod
    def _validar_coordenadas(coordenadas):
        try:
            json.dumps(coordenadas, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as erro:
            raise ErroRequisicao(
                "O campo 'coord' deve conter valores JSON válidos."
            ) from erro
        return coordenadas

    @staticmethod
    def _validar_intervalo(intervalo):
        if isinstance(intervalo, bool) or not isinstance(intervalo, int) or intervalo <= 0:
            raise ErroRequisicao(
                "O campo 'intervalo_transmissao_ms' deve ser um inteiro positivo."
            )
        return intervalo
