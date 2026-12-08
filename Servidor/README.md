# Servidor de monitoramento do galpão

Servidor HTTP Flask para identificar ESP8266, configurar sensores e intervalo de
transmissão, acompanhar disponibilidade e armazenar leituras em CSV usando
pandas. A interface Tkinter inclui um mapa de calor baseado nas leituras
recebidas.

## Executar

Instale as dependências e inicie o servidor:

```powershell
python -m pip install -r Servidor/requirements.txt
python main.py
```

O arquivo `Servidor/dados.csv` é usado por padrão. `create_app` aceita as
configurações `DADOS_CSV` e `DEVICE_TIMEOUT_SECONDS`, úteis para testes e
implantações com caminhos ou tempos de expiração diferentes. Ao iniciar
`main.py`, o servidor HTTP e a interface administrativa Tkinter são iniciados
juntos.

## Simulador móvel

Abra `http://<IP-do-computador-servidor>:5000/` em um celular conectado à mesma
rede Wi-Fi. A página identifica o dispositivo simulado pelo IP informado e
consulta do servidor os sensores/slots e a frequência configurados. Ela não
permite alterar sensores, frequência nem coordenadas. Depois de preenchidos os
valores numéricos, a página envia automaticamente as leituras no intervalo
definido pelo servidor. Os valores ficam preenchidos e são reutilizados a cada
transmissão até o usuário editá-los. A interface também está disponível em
`/simulador`.

Na janela Tkinter, a aba **Dispositivos** permite selecionar um dispositivo
identificado para definir apelido, intervalo em milissegundos e coordenadas
X/Y. Para sensores, selecione um slot
entre `A0` e `A3` e o tipo `Temperatura` ou `Umidade` na área à esquerda; a área
à direita lista até quatro slots configurados e permite remover ou atualizar
um deles. As configurações são mantidas em memória enquanto o servidor está em
execução. Na aba **Mapa e recebimentos**, selecione **Temperatura** ou
**Umidade** acima do mapa. Cada pixel calcula uma média ponderada pela
distância inversa das leituras do tipo selecionado: valores de 0 a 100 percorrem
o espectro azul-ciano-verde-amarelo-vermelho, e a cor escurece conforme aumenta
a distância ao sensor mais próximo, indicando incerteza. O mapa mantém a
proporção 200 × 75 e se ajusta à área disponível. O log à direita mostra apenas
as leituras do tipo de sensor selecionado, com o registro mais recente no topo;
ao trocar o sensor, o log é filtrado novamente. Quando a tabela enche, descarta
os registros mais antigos.

## API

As rotas da API estão em `Servidor/rotas/api.py`; as rotas da página web estão
em `Servidor/rotas/web.py`.

- `POST /api/esp/identificar` — registra ou reconhece um ESP. Corpo:
  `{"ip":"192.168.1.20"}`. Retorna o identificador atribuído e a configuração.
- `GET /api/dispositivos` — lista dispositivos e disponibilidade.
- `GET /api/esp/{id}/configuracoes` — retorna apelido, sensores por slot e
  `intervalo_transmissao_ms`, sem coordenadas.
- `POST /api/esp/{id}/disponibilidade` — heartbeat do dispositivo.
  `GET /api/esp/{id}/disponibilidade` — consulta seu estado, considerado
  indisponível após `DEVICE_TIMEOUT_SECONDS` sem atividade.
- `POST /api/esp/{id}/transmissao` — envia leituras como
  `{"A0":23.7}` ou `{"timestamp":"2026-11-13T04:20:00Z","dados":{"A0":23.7}}`.
  Cada slot precisa estar configurado; todas as leituras são validadas antes
  do armazenamento.
- `POST /api/esp/erro` — registra no terminal uma mensagem de erro do ESP.
  Corpo: `{"ip":"192.168.1.20","id":1,"mensagem":"Falha no DHT11"}`; o campo
  `id` é opcional para erros ocorridos antes da identificação.
- `GET /api/dados` — lista as leituras persistidas; aceita filtros `sensor` e
  `dispositivo_id`.

Cada linha do CSV associa timestamp, dispositivo, IP, apelido, sensor, slot,
valor e coordenadas. Coordenadas são configuradas somente pela interface do
servidor; não são recebidas nem expostas pelas rotas. Valores estruturados são
mantidos como JSON nas colunas `valor` e `coordenadas`.

## Testes

```powershell
python -m unittest discover -s Servidor/tests -v
```
