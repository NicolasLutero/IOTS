from threading import Thread

from Servidor.app import create_app
from Servidor.interface_tkinter import executar_interface

app = create_app()

if __name__ == '__main__':
    servidor = Thread(
        target=lambda: app.run(
            host="0.0.0.0",
            port=5000,
            debug=False,
            use_reloader=False,
            threaded=True,
        ),
        name="servidor-http",
        daemon=True,
    )
    servidor.start()
    executar_interface(app.extensions["gerenciador"])
