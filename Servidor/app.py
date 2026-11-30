from pathlib import Path

from flask import Flask, jsonify
from werkzeug.exceptions import BadRequest

from Servidor.dispositivos import ErroRequisicao
from Servidor.gerenciador import Gerenciador
from Servidor.rotas.api import api_bp
from Servidor.rotas.web import web_bp


def create_app(config=None):
    app = Flask(__name__, template_folder="templates")
    app.config.from_mapping(
        DADOS_CSV=Path(__file__).resolve().parent / "dados.csv",
        DEVICE_TIMEOUT_SECONDS=60,
    )
    if config:
        app.config.update(config)

    app.extensions["gerenciador"] = Gerenciador(
        app.config["DADOS_CSV"], app.config["DEVICE_TIMEOUT_SECONDS"]
    )

    @app.errorhandler(ErroRequisicao)
    def requisicao_invalida(erro):
        return jsonify({"erro": str(erro)}), 400

    @app.errorhandler(KeyError)
    def dispositivo_nao_encontrado(_erro):
        return jsonify({"erro": "Dispositivo não encontrado."}), 404

    @app.errorhandler(BadRequest)
    def json_invalido(erro):
        return jsonify({"erro": erro.description}), 400

    @app.errorhandler(415)
    def tipo_conteudo_invalido(_erro):
        return jsonify(
            {"erro": "Envie um corpo JSON com Content-Type application/json."}
        ), 415

    app.register_blueprint(api_bp)
    app.register_blueprint(web_bp)
    return app