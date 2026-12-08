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


@api_bp.route("/esp/erro", methods=["POST"])
def esp_erro():
    dados = request.get_json()
    if not isinstance(dados, dict):
        raise ErroRequisicao("O corpo da requisição deve ser um objeto JSON.")
    if set(dados) - {"id", "ip", "mensagem"}:
        raise ErroRequisicao("A rota aceita apenas 'id', 'ip' e 'mensagem'.")

    ip = dados.get("ip")
    if not isinstance(ip, str) or not ip.strip():
        raise ErroRequisicao("O campo 'ip' é obrigatório e deve ser texto.")

    esp_id = dados.get("id")
    if esp_id is not None and (
        isinstance(esp_id, bool) or not isinstance(esp_id, int) or esp_id <= 0
    ):
        raise ErroRequisicao("O campo 'id' deve ser um inteiro positivo.")

    mensagem = dados.get("mensagem")
    if not isinstance(mensagem, str) or not mensagem.strip():
        raise ErroRequisicao("O campo 'mensagem' é obrigatório e deve ser texto.")
    if len(mensagem) > 500:
        raise ErroRequisicao("O campo 'mensagem' deve ter no máximo 500 caracteres.")

    mensagem = "".join(
        " " if caractere.isspace() else caractere
        for caractere in mensagem
        if caractere.isprintable() or caractere.isspace()
    )
    mensagem = " ".join(mensagem.split())
    if not mensagem:
        raise ErroRequisicao("A mensagem deve conter caracteres imprimíveis.")

    current_app.logger.error(
        "Erro reportado pelo ESP8266 (id=%s, ip=%s): %s",
        esp_id if esp_id is not None else "nao identificado",
        ip.strip(),
        mensagem,
    )
    return jsonify({"mensagem": "Erro registrado."})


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
