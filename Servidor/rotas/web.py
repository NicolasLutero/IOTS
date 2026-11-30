from flask import Blueprint, render_template


web_bp = Blueprint("web", __name__)


@web_bp.route("/", methods=["GET"])
@web_bp.route("/simulador", methods=["GET"])
def simulador_dispositivo():
    return render_template("dispositivo.html")
