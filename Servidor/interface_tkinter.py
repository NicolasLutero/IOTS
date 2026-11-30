import colorsys
from collections import deque
import math
import queue
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

from Servidor.dispositivos import ErroRequisicao


def calcular_pixel_heatmap(x, y, sensores, raio_confianca=25):
    if not sensores:
        return (0, 0, 0)

    distancias = [
        (math.hypot(x - sx, y - sy), max(0.0, min(100.0, valor)))
        for sx, sy, valor in sensores
    ]
    exatos = [valor for distancia, valor in distancias if distancia < 1e-9]
    if exatos:
        valor_ponderado = sum(exatos) / len(exatos)
        distancia_minima = 0.0
    else:
        distancia_minima = min(distancia for distancia, _valor in distancias)
        valor_ponderado = sum(
            (valor / distancia) for distancia, valor in distancias
        ) / sum(1 / distancia for distancia, _valor in distancias)

    matiz = (2 / 3) * (1 - valor_ponderado / 100)
    vermelho, verde, azul = colorsys.hsv_to_rgb(matiz, 1, 1)
    confianca = 1 / (1 + distancia_minima / raio_confianca)
    return tuple(
        round(componente * confianca * 255)
        for componente in (vermelho, verde, azul)
    )


class InterfaceServidor:
    def __init__(self, raiz, gerenciador):
        self.raiz = raiz
        self.gerenciador = gerenciador
        self._selecionado = None
        self._slots_configurados = {}
        self._fila_transmissoes = queue.SimpleQueue()
        self._maximo_linhas_log = 14
        self._leituras_mapa = {}
        self._historico_log = deque(maxlen=2000)
        self._mapa_imagem = None
        self._mapa_canvas_posicao = (0, 0)

        self.raiz.title("Administração do servidor de monitoramento")
        self.raiz.geometry("1100x650")
        self.raiz.minsize(820, 500)

        self._montar_interface()
        self.gerenciador.adicionar_observador_transmissao(
            self._enfileirar_transmissao
        )
        self._atualizar_dispositivos()
        self._processar_fila_transmissoes()

    def _montar_interface(self):
        self.abas = ttk.Notebook(self.raiz)
        self.abas.pack(fill=tk.BOTH, expand=True)
        principal = ttk.Frame(self.abas, padding=12)
        self.abas.add(principal, text="Dispositivos")
        self._montar_aba_monitoramento()

        ttk.Label(
            principal,
            text="Dispositivos ESP8266",
            font=("Segoe UI", 16, "bold"),
        ).pack(anchor=tk.W)
        ttk.Label(
            principal,
            text="Selecione um dispositivo para definir frequência, sensores, slots e coordenadas.",
        ).pack(anchor=tk.W, pady=(2, 10))

        colunas = (
            "id",
            "ip",
            "apelido",
            "disponivel",
            "frequencia",
            "sensores",
            "coordenadas",
        )
        tabela_frame = ttk.Frame(principal)
        tabela_frame.pack(fill=tk.X)
        self.tabela = ttk.Treeview(
            tabela_frame, columns=colunas, show="headings", height=5
        )
        cabecalhos = {
            "id": ("ID", 45),
            "ip": ("IP", 125),
            "apelido": ("Apelido", 120),
            "disponivel": ("Estado", 85),
            "frequencia": ("Intervalo (ms)", 105),
            "sensores": ("Sensores por slot", 210),
            "coordenadas": ("Coordenadas", 105),
        }
        for coluna, (texto, largura) in cabecalhos.items():
            self.tabela.heading(coluna, text=texto)
            self.tabela.column(coluna, width=largura, anchor=tk.W)
        barra_vertical = ttk.Scrollbar(
            tabela_frame, orient=tk.VERTICAL, command=self.tabela.yview
        )
        self.tabela.configure(yscrollcommand=barra_vertical.set)
        self.tabela.pack(side=tk.LEFT, fill=tk.X, expand=True)
        barra_vertical.pack(side=tk.RIGHT, fill=tk.Y)
        self.tabela.bind("<<TreeviewSelect>>", self._selecionar_dispositivo)

        editor = ttk.LabelFrame(
            principal, text="Configuração do dispositivo", padding=10
        )
        editor.pack(fill=tk.BOTH, expand=True, pady=(12, 0))
        editor.columnconfigure(1, weight=1)

        self.id_var = tk.StringVar()
        self.ip_var = tk.StringVar()
        self.apelido_var = tk.StringVar()
        self.frequencia_var = tk.StringVar()
        self.x_var = tk.StringVar()
        self.y_var = tk.StringVar()

        self._campo(editor, "ID", self.id_var, 0, readonly=True)
        self._campo(editor, "IP", self.ip_var, 1, readonly=True)
        self._campo(editor, "Apelido", self.apelido_var, 2)
        self._campo(editor, "Intervalo de transmissão (ms)", self.frequencia_var, 3)

        slots_frame = ttk.Frame(editor)
        slots_frame.grid(row=4, column=0, columnspan=4, sticky=tk.EW, pady=5)
        slots_frame.columnconfigure(0, weight=1)
        slots_frame.columnconfigure(1, weight=1)

        selecao_frame = ttk.LabelFrame(
            slots_frame, text="Adicionar sensor", padding=8
        )
        selecao_frame.grid(row=0, column=0, sticky=tk.NSEW, padx=(0, 8))
        ttk.Label(selecao_frame, text="Slot").pack(anchor=tk.W)
        self.slot_var = tk.StringVar(value="A0")
        self.slot_combo = ttk.Combobox(
            selecao_frame,
            textvariable=self.slot_var,
            values=("A0", "A1", "A2", "A3"),
            state="readonly",
            width=18,
        )
        self.slot_combo.pack(fill=tk.X, pady=(2, 8))
        ttk.Label(selecao_frame, text="Sensor").pack(anchor=tk.W)
        self.sensor_var = tk.StringVar(value="Temperatura")
        self.sensor_combo = ttk.Combobox(
            selecao_frame,
            textvariable=self.sensor_var,
            values=("Temperatura", "Umidade"),
            state="readonly",
            width=18,
        )
        self.sensor_combo.pack(fill=tk.X, pady=(2, 8))
        ttk.Button(
            selecao_frame, text="Adicionar / atualizar", command=self._adicionar_slot
        ).pack(fill=tk.X)

        configurados_frame = ttk.LabelFrame(
            slots_frame, text="Sensores configurados (máximo 4)", padding=8
        )
        configurados_frame.grid(row=0, column=1, sticky=tk.NSEW)
        self.slots_tabela = ttk.Treeview(
            configurados_frame,
            columns=("slot", "sensor"),
            show="headings",
            height=4,
            selectmode="browse",
        )
        self.slots_tabela.heading("slot", text="Slot")
        self.slots_tabela.heading("sensor", text="Sensor")
        self.slots_tabela.column("slot", width=65, anchor=tk.CENTER)
        self.slots_tabela.column("sensor", width=150, anchor=tk.W)
        self.slots_tabela.pack(fill=tk.X, expand=True)
        ttk.Button(
            configurados_frame, text="Remover selecionado", command=self._remover_slot
        ).pack(fill=tk.X, pady=(5, 0))

        coordenadas = ttk.Frame(editor)
        coordenadas.grid(row=5, column=1, sticky=tk.W, pady=6)
        ttk.Label(editor, text="Coordenadas do galpão").grid(
            row=5, column=0, sticky=tk.W, padx=(0, 10), pady=6
        )
        ttk.Label(coordenadas, text="X").pack(side=tk.LEFT)
        ttk.Entry(coordenadas, textvariable=self.x_var, width=12).pack(
            side=tk.LEFT, padx=(5, 14)
        )
        ttk.Label(coordenadas, text="Y").pack(side=tk.LEFT)
        ttk.Entry(coordenadas, textvariable=self.y_var, width=12).pack(
            side=tk.LEFT, padx=5
        )

        botoes = ttk.Frame(editor)
        botoes.grid(row=6, column=1, sticky=tk.W, pady=(10, 0))
        ttk.Button(
            botoes, text="Salvar configuração", command=self._salvar
        ).pack(side=tk.LEFT)
        ttk.Button(
            botoes,
            text="Atualizar lista",
            command=lambda: self._atualizar_dispositivos(agendar=False),
        ).pack(side=tk.LEFT, padx=8)
        ttk.Label(
            editor,
            text="O simulador lê os sensores e o intervalo configurados antes de enviar os dados.",
            wraplength=600,
        ).grid(row=7, column=0, columnspan=4, sticky=tk.W, pady=(6, 0))

    def _montar_aba_monitoramento(self):
        monitor = ttk.Frame(self.abas, padding=12)
        self.abas.add(monitor, text="Mapa e recebimentos")

        ttk.Label(
            monitor,
            text="Monitoramento do galpão",
            font=("Segoe UI", 16, "bold"),
        ).pack(anchor=tk.W)
        ttk.Label(
            monitor,
            text="O mapa mantém a proporção de 200 × 75; as leituras mais recentes aparecem no topo do log.",
        ).pack(anchor=tk.W, pady=(2, 10))

        painel = ttk.Panedwindow(monitor, orient=tk.HORIZONTAL)
        painel.pack(fill=tk.BOTH, expand=True)

        mapa_frame = ttk.LabelFrame(painel, text="Mapa", padding=8)
        log_frame = ttk.LabelFrame(painel, text="Dados recebidos", padding=8)
        painel.add(mapa_frame, weight=3)
        painel.add(log_frame, weight=2)

        barra_mapa = ttk.Frame(mapa_frame)
        barra_mapa.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(barra_mapa, text="Tipo de sensor:").pack(side=tk.LEFT)
        self.tipo_sensor_mapa_var = tk.StringVar(value="Temperatura")
        self.tipo_sensor_mapa = ttk.Combobox(
            barra_mapa,
            textvariable=self.tipo_sensor_mapa_var,
            values=("Temperatura", "Umidade"),
            state="readonly",
            width=16,
        )
        self.tipo_sensor_mapa.pack(side=tk.LEFT, padx=(6, 0))
        self.tipo_sensor_mapa.bind(
            "<<ComboboxSelected>>", self._tipo_sensor_alterado
        )

        self.mapa_canvas = tk.Canvas(
            mapa_frame,
            background="black",
            highlightthickness=0,
            width=600,
            height=450,
        )
        self.mapa_canvas.pack(fill=tk.BOTH, expand=True)
        self.mapa_canvas.bind("<Configure>", self._desenhar_mapa)
        self._desenhar_mapa()

        colunas = ("timestamp", "dispositivo", "sensor", "slot", "valor")
        self.log_tabela = ttk.Treeview(
            log_frame,
            columns=colunas,
            show="headings",
            height=20,
            style="Log.Treeview",
        )
        titulos = {
            "timestamp": ("Horário", 150),
            "dispositivo": ("Dispositivo", 135),
            "sensor": ("Sensor", 110),
            "slot": ("Slot", 55),
            "valor": ("Valor", 90),
        }
        for coluna, (titulo, largura) in titulos.items():
            self.log_tabela.heading(coluna, text=titulo)
            self.log_tabela.column(coluna, width=largura, anchor=tk.W)
        barra_log = ttk.Scrollbar(
            log_frame, orient=tk.VERTICAL, command=self.log_tabela.yview
        )
        self.log_tabela.configure(yscrollcommand=barra_log.set)
        self.log_tabela.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        barra_log.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_tabela.bind("<Configure>", self._ajustar_historico_visivel)

    def _desenhar_mapa(self, _evento=None):
        largura = self.mapa_canvas.winfo_width()
        altura = self.mapa_canvas.winfo_height()
        if largura <= 1 or altura <= 1:
            return
        margem = 16
        escala = min(
            max((largura - margem * 2) / 200, 0),
            max((altura - margem * 2) / 75, 0),
        )
        mapa_largura = max(1, round(200 * escala))
        mapa_altura = max(1, round(75 * escala))
        esquerda = (largura - mapa_largura) / 2
        topo = (altura - mapa_altura) / 2
        self._mapa_canvas_posicao = (esquerda, topo)
        self._atualizar_heatmap()

    def _atualizar_heatmap(self, _evento=None):
        if not hasattr(self, "mapa_canvas"):
            return
        sensores = self._sensores_do_tipo_selecionado()
        imagem = Image.new("RGB", (200, 75), "black")
        pixels = imagem.load()
        for y in range(75):
            for x in range(200):
                pixels[x, y] = calcular_pixel_heatmap(x + 0.5, y + 0.5, sensores)

        largura = max(1, self.mapa_canvas.winfo_width())
        altura = max(1, self.mapa_canvas.winfo_height())
        margem = 16
        escala = min(
            max((largura - margem * 2) / 200, 0),
            max((altura - margem * 2) / 75, 0),
        )
        dimensoes = (max(1, round(200 * escala)), max(1, round(75 * escala)))
        if dimensoes != imagem.size:
            imagem = imagem.resize(dimensoes, Image.Resampling.NEAREST)
        self._mapa_imagem = ImageTk.PhotoImage(imagem, master=self.mapa_canvas)
        esquerda, topo = self._mapa_canvas_posicao
        self.mapa_canvas.delete("mapa")
        self.mapa_canvas.create_image(
            esquerda,
            topo,
            image=self._mapa_imagem,
            anchor=tk.NW,
            tags="mapa",
        )

    def _sensores_do_tipo_selecionado(self):
        tipo_selecionado = self.tipo_sensor_mapa_var.get().casefold()
        sensores = []
        for leitura in self._leituras_mapa.values():
            coordenadas = leitura.get("coordenadas")
            valor = leitura.get("valor")
            if (
                leitura["sensor"].casefold() != tipo_selecionado
                or not isinstance(coordenadas, dict)
                or not isinstance(valor, (int, float))
                or isinstance(valor, bool)
                or not math.isfinite(valor)
            ):
                continue
            x = coordenadas.get("x")
            y = coordenadas.get("y")
            if (
                not isinstance(x, (int, float))
                or not isinstance(y, (int, float))
                or not 0 <= x <= 200
                or not 0 <= y <= 75
            ):
                continue
            sensores.append((x, y, float(valor)))
        return sensores

    def _enfileirar_transmissao(self, registros):
        for registro in registros:
            self._fila_transmissoes.put(dict(registro))

    def _processar_fila_transmissoes(self):
        atualizar_mapa = False
        atualizar_log = False
        while not self._fila_transmissoes.empty():
            registro = self._fila_transmissoes.get()
            tipo_selecionado = self.tipo_sensor_mapa_var.get().casefold()
            leitura_selecionada = (
                registro["sensor"].casefold() == tipo_selecionado
            )
            self._registrar_leitura(registro)
            atualizar_log = True
            atualizar_mapa = atualizar_mapa or leitura_selecionada
        if atualizar_mapa:
            self._atualizar_heatmap()
        if atualizar_log:
            self._renderizar_log()
        self.raiz.after(150, self._processar_fila_transmissoes)

    def _registrar_leitura(self, registro):
        self._historico_log.appendleft(dict(registro))
        self._leituras_mapa[
            (registro["dispositivo_id"], registro["slot"])
        ] = dict(registro)

    def _adicionar_linha_log(self, registro):
        self._registrar_leitura(registro)
        tipo_selecionado = self.tipo_sensor_mapa_var.get().casefold()
        if registro["sensor"].casefold() == tipo_selecionado:
            self._atualizar_heatmap()
        self._renderizar_log()

    def _tipo_sensor_alterado(self, _evento=None):
        self._atualizar_heatmap()
        self._renderizar_log()

    def _renderizar_log(self):
        for item in self.log_tabela.get_children():
            self.log_tabela.delete(item)
        tipo_selecionado = self.tipo_sensor_mapa_var.get().casefold()
        leituras_visiveis = (
            leitura
            for leitura in self._historico_log
            if leitura["sensor"].casefold() == tipo_selecionado
        )
        limite = self._limite_linhas_visiveis()
        for leitura in tuple(leituras_visiveis)[:limite]:
            dispositivo = (
                f"#{leitura['dispositivo_id']} {leitura['apelido']}".strip()
            )
            valor = leitura["valor"]
            if isinstance(valor, (dict, list)):
                valor = str(valor)
            self.log_tabela.insert(
                "",
                tk.END,
                values=(
                    leitura["timestamp"],
                    dispositivo,
                    self._nome_sensor(leitura["sensor"]),
                    leitura["slot"],
                    valor,
                ),
            )
        itens = self.log_tabela.get_children()
        if itens:
            self.log_tabela.see(itens[0])

    def _limite_linhas_visiveis(self):
        altura = self.log_tabela.winfo_height()
        if altura <= 1:
            return self._maximo_linhas_log
        altura_linha = 22
        altura_cabecalho = 28
        return max(1, (altura - altura_cabecalho) // altura_linha)

    def _ajustar_historico_visivel(self, _evento=None):
        itens = self.log_tabela.get_children()
        limite = self._limite_linhas_visiveis()
        while len(itens) > limite:
            self.log_tabela.delete(itens[-1])
            itens = itens[:-1]

    @staticmethod
    def _campo(pai, rotulo, variavel, linha, readonly=False):
        ttk.Label(pai, text=rotulo).grid(
            row=linha, column=0, sticky=tk.W, padx=(0, 10), pady=5
        )
        entrada = ttk.Entry(pai, textvariable=variavel, width=35)
        entrada.grid(row=linha, column=1, sticky=tk.EW, pady=5)
        if readonly:
            entrada.state(["readonly"])

    def _atualizar_dispositivos(self, agendar=True):
        dispositivos = self.gerenciador.listar_dispositivos_para_interface()
        ids_presentes = set()
        for dispositivo in dispositivos:
            sensores = ", ".join(
                f"{slot}={self._nome_sensor(sensor)}"
                for slot, sensor in dispositivo["slots"].items()
            )
            coordenadas = dispositivo["coordenadas"]
            coord_texto = (
                f"({coordenadas['x']}, {coordenadas['y']})"
                if coordenadas is not None
                else "Não definida"
            )
            esp_id = dispositivo["id"]
            iid = str(esp_id)
            ids_presentes.add(iid)
            valores = (
                esp_id,
                dispositivo["ip"],
                dispositivo["apelido"],
                "Online" if dispositivo["disponivel"] else "Offline",
                dispositivo["intervalo_transmissao_ms"],
                sensores or "Não configurados",
                coord_texto,
            )
            if self.tabela.exists(iid):
                self.tabela.item(iid, values=valores)
            else:
                self.tabela.insert("", tk.END, iid=iid, values=valores)
        for item in self.tabela.get_children():
            if item not in ids_presentes:
                self.tabela.delete(item)
        if agendar:
            self.raiz.after(1000, self._atualizar_dispositivos)

    def _selecionar_dispositivo(self, _evento=None):
        selecao = self.tabela.selection()
        if not selecao:
            return
        esp_id = int(selecao[0])
        dispositivo = next(
            (
                item
                for item in self.gerenciador.listar_dispositivos_para_interface()
                if item["id"] == esp_id
            ),
            None,
        )
        if dispositivo is None:
            return
        self._selecionado = esp_id
        self.id_var.set(str(esp_id))
        self.ip_var.set(dispositivo["ip"])
        self.apelido_var.set(dispositivo["apelido"])
        self.frequencia_var.set(str(dispositivo["intervalo_transmissao_ms"]))
        coordenadas = dispositivo["coordenadas"] or {}
        self.x_var.set(str(coordenadas.get("x", "")))
        self.y_var.set(str(coordenadas.get("y", "")))
        self._slots_configurados = {
            slot: self._nome_sensor(sensor)
            for slot, sensor in dispositivo["slots"].items()
            if slot in ("A0", "A1", "A2", "A3")
        }
        self._atualizar_tabela_slots()

    def _salvar(self):
        if self._selecionado is None:
            messagebox.showwarning(
                "Selecione um dispositivo", "Selecione um dispositivo na lista."
            )
            return
        try:
            frequencia = int(self.frequencia_var.get().strip())
            coordenadas = {
                "x": self._numero_coordenada(self.x_var.get(), "X"),
                "y": self._numero_coordenada(self.y_var.get(), "Y"),
            }
            self.gerenciador.configurar_dispositivo_pelo_servidor(
                self._selecionado,
                self.apelido_var.get().strip(),
                coordenadas,
                dict(self._slots_configurados),
                frequencia,
            )
        except (ValueError, ErroRequisicao) as erro:
            messagebox.showerror("Configuração inválida", str(erro))
            return

        self._atualizar_dispositivos(agendar=False)
        messagebox.showinfo(
            "Configuração salva",
            "A página de simulação utilizará a configuração atualizada.",
        )

    def _adicionar_slot(self):
        try:
            novos_slots = self._validar_slot(
                self._slots_configurados,
                self.slot_var.get(),
                self.sensor_var.get(),
            )
        except ValueError as erro:
            messagebox.showwarning("Slot não adicionado", str(erro))
            return
        self._slots_configurados = novos_slots
        self._atualizar_tabela_slots()

    def _remover_slot(self):
        selecao = self.slots_tabela.selection()
        if not selecao:
            messagebox.showinfo(
                "Selecione um sensor", "Selecione um slot para removê-lo."
            )
            return
        self._slots_configurados.pop(selecao[0], None)
        self._atualizar_tabela_slots()

    def _atualizar_tabela_slots(self):
        for item in self.slots_tabela.get_children():
            self.slots_tabela.delete(item)
        for slot in ("A0", "A1", "A2", "A3"):
            sensor = self._slots_configurados.get(slot)
            if sensor is not None:
                self.slots_tabela.insert(
                    "", tk.END, iid=slot, values=(slot, sensor)
                )

    @staticmethod
    def _validar_slot(slots, slot, sensor):
        if slot not in ("A0", "A1", "A2", "A3"):
            raise ValueError("Selecione um slot entre A0 e A3.")
        if sensor not in ("Temperatura", "Umidade"):
            raise ValueError("Selecione Temperatura ou Umidade.")
        if slot not in slots and len(slots) >= 4:
            raise ValueError("Cada dispositivo pode ter no máximo quatro slots.")
        return {**slots, slot: sensor}

    @staticmethod
    def _numero_coordenada(valor, eixo):
        try:
            numero = float(valor.strip())
        except ValueError as erro:
            raise ValueError(f"Informe uma coordenada válida para {eixo}.") from erro
        if not math.isfinite(numero):
            raise ValueError(f"A coordenada {eixo} precisa ser um número finito.")
        return numero

    @staticmethod
    def _nome_sensor(sensor):
        return sensor["sensor"] if isinstance(sensor, dict) else sensor


def executar_interface(gerenciador):
    raiz = tk.Tk()
    InterfaceServidor(raiz, gerenciador)
    raiz.mainloop()
