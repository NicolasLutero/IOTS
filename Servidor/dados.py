import json
from pathlib import Path
from threading import Lock

import pandas as pd


COLUNAS_DADOS = [
    "timestamp",
    "dispositivo_id",
    "ip",
    "apelido",
    "sensor",
    "slot",
    "valor",
    "coordenadas",
]


class Dados:
    def __init__(self, caminho_csv="dados.csv"):
        self.caminho_csv = Path(caminho_csv)
        self.caminho_csv.parent.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()

    def registrar(self, registros):
        if not registros:
            return
        linhas = []
        for registro in registros:
            linha = dict(registro)
            linha["valor"] = json.dumps(
                linha["valor"], ensure_ascii=False, allow_nan=False
            )
            linha["coordenadas"] = json.dumps(
                linha["coordenadas"], ensure_ascii=False, allow_nan=False
            )
            linhas.append(linha)

        novos_dados = pd.DataFrame(linhas, columns=COLUNAS_DADOS)
        with self._lock:
            if self.caminho_csv.exists() and self.caminho_csv.stat().st_size:
                dados_existentes = pd.read_csv(
                    self.caminho_csv, dtype=str, keep_default_na=False
                )
                if list(dados_existentes.columns) != COLUNAS_DADOS:
                    raise ValueError(
                        f"O arquivo {self.caminho_csv} não corresponde ao formato esperado."
                    )
                todos_dados = pd.concat(
                    [dados_existentes, novos_dados], ignore_index=True
                )
            else:
                todos_dados = novos_dados
            caminho_temporario = self.caminho_csv.with_suffix(
                self.caminho_csv.suffix + ".tmp"
            )
            todos_dados.to_csv(
                caminho_temporario, index=False, encoding="utf-8"
            )
            caminho_temporario.replace(self.caminho_csv)

    def listar(self, sensor=None, dispositivo_id=None):
        with self._lock:
            if not self.caminho_csv.exists() or not self.caminho_csv.stat().st_size:
                return []
            dados = pd.read_csv(
                self.caminho_csv, dtype=str, keep_default_na=False
            )
        if list(dados.columns) != COLUNAS_DADOS:
            raise ValueError(
                f"O arquivo {self.caminho_csv} não corresponde ao formato esperado."
            )
        if sensor is not None:
            dados = dados[dados["sensor"] == sensor]
        if dispositivo_id is not None:
            dados = dados[dados["dispositivo_id"] == str(dispositivo_id)]

        registros = dados.to_dict(orient="records")
        for registro in registros:
            registro["valor"] = json.loads(registro["valor"])
            registro["coordenadas"] = json.loads(registro["coordenadas"])
            registro["dispositivo_id"] = int(registro["dispositivo_id"])
        return registros
