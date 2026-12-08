#include <Arduino.h>
#include <ArduinoJson.h>
#include <DHT.h>
#include <ESP8266HTTPClient.h>
#include <ESP8266WiFi.h>
#include <WiFiClient.h>

#if __has_include("config.local.h")
#include "config.local.h"
#endif
#include "config.example.h"

namespace {

constexpr unsigned long STATUS_INTERVAL_MS = 5000;
constexpr unsigned long STATUS_LED_INTERVAL_MS = 500;
constexpr unsigned long IDENTIFICATION_RETRY_INTERVAL_MS = 5000;
constexpr unsigned long CONFIG_CHECK_INTERVAL_MS = 1000;
constexpr unsigned long WIFI_ERROR_RETRY_INTERVAL_MS = 5000;
constexpr unsigned long HTTP_TIMEOUT_MS = 5000;
unsigned long lastStatusMs = 0;
unsigned long lastStatusLedMs = 0;
unsigned long lastIdentificationAttemptMs = 0;
unsigned long lastConfigCheckMs = 0;
unsigned long lastWifiErrorReportMs = 0;
bool connectionReported = false;
bool statusLedOn = false;
bool wifiErrorPending = false;
int deviceId = 0;
DHT dht(DHT_DATA_PIN, DHT11);

String serverEndpoint(const String& path) {
  String baseUrl = SERVER_URL;
  while (baseUrl.endsWith("/")) {
    baseUrl.remove(baseUrl.length() - 1);
  }
  return baseUrl + path;
}

bool reportError(const String& message) {
  Serial.printf("Erro ESP8266: %s\n", message.c_str());
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Erro nao enviado: Wi-Fi desconectado.");
    return false;
  }

  WiFiClient client;
  HTTPClient http;
  if (!http.begin(client, serverEndpoint("/api/esp/erro"))) {
    Serial.println("Nao foi possivel iniciar o envio do erro ao servidor.");
    return false;
  }

  http.setTimeout(HTTP_TIMEOUT_MS);
  http.addHeader("Content-Type", "application/json");

  StaticJsonDocument<512> request;
  request["ip"] = WiFi.localIP().toString();
  if (deviceId > 0) {
    request["id"] = deviceId;
  }
  request["mensagem"] = message.substring(0, 500);
  String requestBody;
  serializeJson(request, requestBody);

  const int status = http.POST(requestBody);
  const String responseBody = http.getString();
  http.end();

  if (status < HTTP_CODE_OK || status >= HTTP_CODE_MULTIPLE_CHOICES) {
    Serial.printf("O servidor nao registrou o erro (HTTP %d): %s\n", status,
                  responseBody.c_str());
    return false;
  }

  Serial.println("Erro registrado no terminal do servidor.");
  return true;
}

bool identifyDevice() {
  WiFiClient client;
  HTTPClient http;
  if (!http.begin(client, serverEndpoint("/api/esp/identificar"))) {
    reportError("Nao foi possivel iniciar a requisicao de identificacao.");
    return false;
  }

  http.setTimeout(HTTP_TIMEOUT_MS);
  http.addHeader("Content-Type", "application/json");

  StaticJsonDocument<96> request;
  request["ip"] = WiFi.localIP().toString();
  String requestBody;
  serializeJson(request, requestBody);

  const int status = http.POST(requestBody);
  const String responseBody = http.getString();
  http.end();

  if (status != HTTP_CODE_OK && status != HTTP_CODE_CREATED) {
    reportError("Identificacao falhou (HTTP " + String(status) + ").");
    return false;
  }

  StaticJsonDocument<256> response;
  const DeserializationError error = deserializeJson(response, responseBody);
  if (error || !response["id"].is<int>()) {
    reportError("Resposta de identificacao invalida: campo 'id' ausente.");
    return false;
  }

  deviceId = response["id"].as<int>();
  if (deviceId <= 0) {
    reportError("O servidor retornou um ID de dispositivo invalido.");
    deviceId = 0;
    return false;
  }

  Serial.printf("Dispositivo identificado pelo servidor. ID: %d\n", deviceId);
  return true;
}

bool transmitReading(float reading);

void sendFailureMarker(const String& message) {
  const bool markerSent = transmitReading(91.0f);
  reportError(message);
  if (!markerSent) {
    reportError("Nao foi possivel enviar o marcador de falha 91 no slot A0.");
  }
}

bool transmitReading(float reading) {
  WiFiClient client;
  HTTPClient http;
  const String path =
      "/api/esp/" + String(deviceId) + "/transmissao";
  if (!http.begin(client, serverEndpoint(path))) {
    Serial.println("Erro ao iniciar a transmissao da leitura.");
    return false;
  }

  http.setTimeout(HTTP_TIMEOUT_MS);
  http.addHeader("Content-Type", "application/json");

  StaticJsonDocument<64> request;
  request["A0"] = reading;
  String requestBody;
  serializeJson(request, requestBody);

  const int status = http.POST(requestBody);
  const String responseBody = http.getString();
  http.end();

  if (status < HTTP_CODE_OK || status >= HTTP_CODE_MULTIPLE_CHOICES) {
    Serial.printf("Transmissao falhou (HTTP %d): %s\n", status,
                  responseBody.c_str());
    return false;
  }

  Serial.printf("Leitura enviada no slot A0: %.1f\n", reading);
  return true;
}

void checkServerConfiguration() {
  WiFiClient client;
  HTTPClient http;
  const String path =
      "/api/esp/" + String(deviceId) + "/configuracoes";
  if (!http.begin(client, serverEndpoint(path))) {
    reportError("Nao foi possivel iniciar a consulta de configuracoes.");
    return;
  }

  http.setTimeout(HTTP_TIMEOUT_MS);
  const int status = http.GET();
  const String responseBody = http.getString();
  http.end();

  if (status != HTTP_CODE_OK) {
    reportError("Consulta de configuracoes falhou (HTTP " + String(status) +
                ").");
    return;
  }

  StaticJsonDocument<512> response;
  const DeserializationError error = deserializeJson(response, responseBody);
  if (error || !response["slots"].is<JsonObject>()) {
    reportError("Resposta de configuracoes invalida.");
    return;
  }

  JsonVariant slotConfig = response["slots"]["A0"];
  String sensorType;
  if (slotConfig.is<const char*>()) {
    sensorType = slotConfig.as<String>();
  } else if (slotConfig.is<JsonObject>()) {
    sensorType = slotConfig["sensor"].as<String>();
  }

  if (sensorType.equalsIgnoreCase("umidade")) {
    const float humidity = dht.readHumidity();
    if (isnan(humidity)) {
      sendFailureMarker("Falha na leitura de umidade do DHT11.");
      return;
    }
    if (!transmitReading(humidity)) {
      sendFailureMarker("Falha ao enviar a leitura de umidade.");
    }
  } else if (sensorType.equalsIgnoreCase("temperatura")) {
    const float temperature = dht.readTemperature();
    if (isnan(temperature)) {
      sendFailureMarker("Falha na leitura de temperatura do DHT11.");
      return;
    }
    if (!transmitReading(temperature)) {
      sendFailureMarker("Falha ao enviar a leitura de temperatura.");
    }
  }
}

}  // namespace

void setup() {
  Serial.begin(115200);
  delay(100);

  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, HIGH);
  dht.begin();

  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  Serial.println();
  Serial.println("Teste de conexao ESP8266 iniciado.");
  Serial.printf("Conectando a rede: %s\n", WIFI_SSID);
}

void loop() {
  const unsigned long now = millis();
  if (now - lastStatusLedMs >= STATUS_LED_INTERVAL_MS) {
    statusLedOn = !statusLedOn;
    digitalWrite(LED_BUILTIN, statusLedOn ? LOW : HIGH);
    lastStatusLedMs = now;
  }

  if (WiFi.status() == WL_CONNECTED) {
    if (!connectionReported) {
      Serial.println("Conexao Wi-Fi estabelecida.");
      Serial.printf("IP: %s\n", WiFi.localIP().toString().c_str());
      Serial.printf("Sinal: %d dBm\n", WiFi.RSSI());
      connectionReported = true;
    }

    if (wifiErrorPending &&
        (lastWifiErrorReportMs == 0 ||
         now - lastWifiErrorReportMs >= WIFI_ERROR_RETRY_INTERVAL_MS)) {
      lastWifiErrorReportMs = now;
      if (reportError("A conexao Wi-Fi foi interrompida e restabelecida.")) {
        wifiErrorPending = false;
      }
    }

    if (deviceId == 0 &&
        (lastIdentificationAttemptMs == 0 ||
         now - lastIdentificationAttemptMs >=
             IDENTIFICATION_RETRY_INTERVAL_MS)) {
      lastIdentificationAttemptMs = now;
      identifyDevice();
    }

    if (deviceId > 0 &&
        (lastConfigCheckMs == 0 ||
         now - lastConfigCheckMs >= CONFIG_CHECK_INTERVAL_MS)) {
      lastConfigCheckMs = now;
      checkServerConfiguration();
    }

    delay(100);
    return;
  }

  if (connectionReported) {
    Serial.println("Conexao Wi-Fi perdida; aguardando reconexao...");
    connectionReported = false;
    deviceId = 0;
    lastIdentificationAttemptMs = 0;
    lastConfigCheckMs = 0;
    wifiErrorPending = true;
    lastWifiErrorReportMs = 0;
  }

  if (now - lastStatusMs >= STATUS_INTERVAL_MS) {
    Serial.printf("Aguardando Wi-Fi (status=%d)...\n", WiFi.status());
    lastStatusMs = now;
  }
  delay(100);
}
