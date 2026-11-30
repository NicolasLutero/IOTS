from flask import Blueprint, current_app, jsonify, request

from Servidor.dispositivos import ErroRequisicao


api_bp = Blueprint("api", __name__, url_prefix="/api")


def _gerenciador():
    return current_app.extensions["gerenciador"]


@api_bp.route("/esp/identificar", methods=["POST"])
def esp_identificar():
    resultado, criado = _gerenciador().identificar(request.get_json())
    return jsonify(resultado), (201 if criado else 200)


@api_bp.route("/dispositivos", methods=["GET"])
def listar_dispositivos():
    return jsonify({"dispositivos": _gerenciador().listar_dispositivos()})


@api_bp.route("/esp/<int:esp_id>/configuracoes", methods=["GET"])
def esp_configuracoes(esp_id):
    return jsonify(_gerenciador().obter_configuracoes(esp_id))


@api_bp.route("/esp/<int:esp_id>/transmissao", methods=["POST"])
def esp_transmissao(esp_id):
    resultado = _gerenciador().receber_dados(esp_id, request.get_json())
    return jsonify(resultado)


@api_bp.route("/esp/<int:esp_id>/disponibilidade", methods=["POST"])
def esp_disponibilidade(esp_id):
    return jsonify(_gerenciador().registrar_disponibilidade(esp_id))


@api_bp.route("/esp/<int:esp_id>/disponibilidade", methods=["GET"])
def consultar_disponibilidade(esp_id):
    return jsonify(_gerenciador().consultar_disponibilidade(esp_id))


@api_bp.route("/dados", methods=["GET"])
def listar_dados():
    dispositivo_id = request.args.get("dispositivo_id")
    if dispositivo_id is not None:
        try:
            dispositivo_id = int(dispositivo_id)
        except ValueError as erro:
            raise ErroRequisicao(
                "O filtro 'dispositivo_id' deve ser um inteiro."
            ) from erro
    registros = _gerenciador().listar_dados(
        sensor=request.args.get("sensor"), dispositivo_id=dispositivo_id
    )
    for registro in registros:
        registro.pop("coordenadas", None)
    return jsonify({"quantidade": len(registros), "dados": registros})
