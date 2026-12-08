# Teste ESP8266

Projeto PlatformIO para placas NodeMCU ESP8266 com sensor DHT11. O firmware
conecta a placa ao Wi-Fi, identifica-se em `POST /api/esp/identificar` e
consulta `GET /api/esp/{id}/configuracoes` a cada segundo. Se o slot logico
`A0` estiver configurado como `Umidade` ou `Temperatura`, envia apenas essa
leitura para `/api/esp/{id}/transmissao`. Se `A0` nao estiver configurado com
um desses tipos, nao envia leituras. Erros detectados sao enviados a
`POST /api/esp/erro` para aparecer no terminal do servidor. Se a leitura do
DHT11 ou o envio do valor falhar, o ESP tambem tenta enviar `91` no slot `A0`.
O LED integrado pisca enquanto o programa esta executando.

Na montagem da imagem, o pino DATA do DHT11 vai ao GPIO4 (D2) da placa; VCC
vai a 3.3 V e GND a GND. `A0` e o slot logico do servidor, nao o pino analogico
da placa.

## Configuracao

Crie `ESP8266/include/config.local.h` (ignorado pelo Git) com os dados da rede
Wi-Fi:

```cpp
#define WIFI_SSID "nome-da-rede"
#define WIFI_PASSWORD "senha-da-rede"
#define SERVER_URL "http://192.168.1.100:5000"
```

Altere `SERVER_URL` para o IP e a porta do computador que executa o servidor
na rede de teste. O exemplo usa a porta 5000. Os valores de `config.example.h`
permitem compilar sem esse arquivo, mas precisam ser substituidos para
conectar-se à rede e ao servidor reais.

## Compilar e enviar

Instale PlatformIO no ambiente virtual do repositorio:

```powershell
.\.venv\Scripts\python.exe -m pip install platformio
```

Execute o script; ele compila e, se encontrar uma unica porta serial, tenta
enviar o firmware automaticamente. Na primeira compilacao, PlatformIO baixa
as ferramentas e bibliotecas necessarias.

Na raiz do repositorio, o comando Python compila e envia o firmware; o
PlatformIO detecta a porta serial automaticamente:

```powershell
python .\executar_esp8266.py
```

Se necessario, informe a porta explicitamente:

```powershell
python .\executar_esp8266.py --port COM5
```

O script PowerShell abaixo continua disponivel como alternativa:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\ESP8266\build.ps1
```

Se houver varias portas seriais, escolha explicitamente a da placa:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\ESP8266\build.ps1 -Port COM3
```

O envio requer o driver USB-serial da placa e que ela esteja conectada. Abra o
monitor serial em 115200 baud para conferir o resultado. Para usar outro modelo
ESP8266, ajuste `board` em `platformio.ini`.

```powershell
.\.venv\Scripts\pio.exe device monitor -p COM5 -b 115200
```
