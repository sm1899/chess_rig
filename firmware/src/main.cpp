#include <Arduino.h>
#include <Adafruit_NeoPixel.h>
#include <NimBLEDevice.h>
#include <cstring>
#include "board_scanner.h"
#include "chess_engine.h"

chessrig::BoardScanner scanner;
chessrig::ChessEngine engine;

chessrig::Color stableObs[64];
chessrig::Color prevObs[64];
int stableCount = 0;
bool polarityAgnostic = false;
bool adsReady = false;
bool lastIllegal = false;
bool awaitingInitialSetup = false;
bool gameOverSent = false;
uint32_t lastMoveMs = 0;
constexpr uint32_t GAME_OVER_DELAY_MS = 3000; // A piece that is still being slid can look like mate for a moment

enum class LedState : uint8_t {
    CALIBRATING,
    READY_WHITE,
    READY_BLACK,
    LIFTED,
    COMMITTED_FLASH,
    ILLEGAL,
    GAME_OVER,
    ADC_ERROR,
};

LedState ledState = LedState::CALIBRATING;
uint32_t flashUntilMs = 0;

// BLE Nordic UART Service for wireless PGN / phone app bridge
BLEServer* bleServer = nullptr;
BLECharacteristic* bleTxChar = nullptr;
bool bleConnected = false;

class ServerCallbacks : public BLEServerCallbacks {
    void onConnect(BLEServer*) override { bleConnected = true; }
    void onDisconnect(BLEServer* s) override {
        bleConnected = false;
        s->getAdvertising()->start();
    }
};

#ifndef PIN_ONBOARD_RGB
#define PIN_ONBOARD_RGB 48 // WeAct ESP32S3-B uses GPIO 48; build with -DPIN_ONBOARD_RGB=38 for DevKitC-1 v1.1 boards
#endif

// Separate NeoPixel objects prevent arduino-esp32 single-channel RMT state conflicts across 2 GPIOs
Adafruit_NeoPixel extLed(1, chessrig::PIN_STATUS_LED, NEO_GRB + NEO_KHZ800);
Adafruit_NeoPixel onboardLed(1, PIN_ONBOARD_RGB, NEO_GRB + NEO_KHZ800);
uint8_t lastLedR = 255, lastLedG = 255, lastLedB = 255;

void setStatusLed(uint8_t r, uint8_t g, uint8_t b) {
    if (r == lastLedR && g == lastLedG && b == lastLedB) return;
    lastLedR = r; lastLedG = g; lastLedB = b;
    extLed.setPixelColor(0, extLed.Color(r, g, b));
    extLed.show();
    onboardLed.setPixelColor(0, onboardLed.Color(r, g, b));
    onboardLed.show();
}

LedState restingLed() {
    if (engine.isGameOver()) return LedState::GAME_OVER;
    return engine.turn() == chessrig::Color::WHITE ? LedState::READY_WHITE : LedState::READY_BLACK;
}

void updateStatusLed() {
    uint32_t now = millis();
    if (ledState == LedState::COMMITTED_FLASH && now < flashUntilMs) {
        setStatusLed(4, 34, 14);
        return;
    }
    if (ledState == LedState::COMMITTED_FLASH) {
        ledState = restingLed();
    }

    switch (ledState) {
        case LedState::CALIBRATING: {
            uint8_t v = (now / 25) % 40;
            uint8_t b = (v < 20) ? v : (40 - v);
            setStatusLed(26 + b / 2, 16 + b / 3, 4); // Soft warm amber breathe
            break;
        }
        case LedState::READY_WHITE:
            setStatusLed(24, 18, 10); // Subtle warm wood glow
            break;
        case LedState::READY_BLACK:
            setStatusLed(12, 18, 22); // Subtle cool ivory glow
            break;
        case LedState::LIFTED:
            setStatusLed(10, 10, 8);  // Dim neutral while moving
            break;
        case LedState::ILLEGAL: {
            bool on = ((now / 280) % 2) == 0;
            setStatusLed(on ? 42 : 6, on ? 6 : 2, 0); // Soft red pulse until fixed
            break;
        }
        case LedState::GAME_OVER: {
            bool alt = ((now / 700) % 2) == 0;
            setStatusLed(alt ? 8 : 28, alt ? 26 : 22, alt ? 24 : 6);
            break;
        }
        case LedState::ADC_ERROR:
            setStatusLed(((now / 160) % 2) ? 48 : 0, 0, 0);
            break;
        default:
            break;
    }
}

void emitLine(const String& line) {
    if (Serial) {
        Serial.println(line);
    }
    if (bleConnected && bleTxChar) {
        bleTxChar->setValue(line.c_str());
        bleTxChar->notify();
    }
}

void emitEvent(const char* event, const std::string& reason) {
    emitLine(String("{\"event\":\"") + event + "\",\"reason\":\"" + reason.c_str() + "\"}");
}

void startGame(const char* event) {
    engine.reset();
    lastIllegal = false;
    gameOverSent = false;
    emitLine(String("{\"event\":\"") + event + "\"}");
    ledState = LedState::READY_WHITE;
}

void setupBle() {
    NimBLEDevice::init("chess_rig");
    bleServer = NimBLEDevice::createServer();
    bleServer->setCallbacks(new ServerCallbacks());
    BLEService* svc = bleServer->createService("6E400001-B5A3-F393-E0A9-E50E24DCCA9E");
    bleTxChar = svc->createCharacteristic("6E400003-B5A3-F393-E0A9-E50E24DCCA9E", NIMBLE_PROPERTY::NOTIFY);
    svc->start();
    NimBLEDevice::getAdvertising()->addServiceUUID(svc->getUUID());
    NimBLEDevice::getAdvertising()->start();
}

void setup() {
    Serial.begin(115200);
    Serial.setTxTimeoutMs(0); // Never block USB-CDC when powered from a standalone 5V wall adapter
    extLed.begin();
    onboardLed.begin();
    ledState = LedState::CALIBRATING;
    updateStatusLed();

    setupBle();
    adsReady = scanner.begin();
    if (!adsReady) {
        ledState = LedState::ADC_ERROR;
        if (Serial) Serial.println("{\"err\":\"ADS1115 not found at 0x48\"}");
    } else {
        delay(800);
        scanner.calibrateEmptyBoard();
        awaitingInitialSetup = true;
        ledState = LedState::READY_WHITE;
        emitLine("{\"event\":\"ready\",\"mode\":\"purist_devkitc1\"}");
    }
    updateStatusLed();
    memset(stableObs, 0, sizeof(stableObs));
    memset(prevObs, 0, sizeof(prevObs));
}

void handleSerialCmd() {
    if (!Serial.available()) return;
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();
    if (cmd == "CAL") {
        scanner.calibrateEmptyBoard();
        emitLine("{\"ok\":\"calibrated\"}");
        ledState = LedState::COMMITTED_FLASH;
        flashUntilMs = millis() + 250;
    } else if (cmd == "RESET") {
        engine.reset();
        lastIllegal = false;
        gameOverSent = false;
        emitLine("{\"ok\":\"reset\"}");
        ledState = LedState::READY_WHITE;
    } else if (cmd == "POLARITY_OFF") {
        polarityAgnostic = true;
        emitLine("{\"ok\":\"polarity_agnostic=true\"}");
    } else if (cmd == "POLARITY_ON") {
        polarityAgnostic = false;
        emitLine("{\"ok\":\"polarity_agnostic=false\"}");
    }
}

void loop() {
    handleSerialCmd();
    updateStatusLed();
    if (!adsReady) {
        delay(50);
        return;
    }

    if (ledState == LedState::GAME_OVER && !gameOverSent && millis() - lastMoveMs >= GAME_OVER_DELAY_MS) {
        gameOverSent = true;
        emitLine(String("{\"event\":\"game_over\",\"result\":\"") + engine.gameResult().c_str() + "\",\"reason\":\"" +
                 engine.endReason().c_str() + "\"}");
    }

    chessrig::Color obs[64];
    scanner.scanBoard(obs);

    if (memcmp(obs, prevObs, sizeof(obs)) == 0) {
        if (stableCount < 10) ++stableCount;
    } else {
        memcpy(prevObs, obs, sizeof(obs));
        stableCount = 0;
    }

    // Require 3 consecutive stable scans (~320-400 ms at 860 SPS + loop interval)
    if (stableCount == 3 && memcmp(obs, stableObs, sizeof(obs)) != 0) {
        memcpy(stableObs, obs, sizeof(obs));

        const bool startPosition = chessrig::ChessEngine::matchesStartPosition(obs, polarityAgnostic);

        if (awaitingInitialSetup) {
            if (startPosition) {
                awaitingInitialSetup = false;
                startGame("board_ready");
            }
            return;
        }
        if (gameOverSent) { // Finished: nothing counts until the pieces are back on their starting squares
            if (startPosition) startGame("new_game");
            return;
        }

        auto res = engine.evaluateObservedSensors(obs, polarityAgnostic);
        // Not a new game if a legal move leads there, such as the last one in 1. Nf3 Nf6 2. Ng1 Ng8
        if (startPosition && res.status == chessrig::ScanDeltaResult::Status::ILLEGAL_POSITION) {
            startGame("new_game");
            return;
        }

        switch (res.status) {
            case chessrig::ScanDeltaResult::Status::MOVE_CORRECTED:
                emitLine(String("{\"undo\":\"") + res.undone.c_str() + "\"}");
                [[fallthrough]];
            case chessrig::ScanDeltaResult::Status::MOVE_COMMITTED: {
                lastIllegal = false;
                lastMoveMs = millis();
                String json = String("{\"move\":\"") + res.move.san.c_str() + "\",\"from\":\"" +
                              chessrig::ChessEngine::sqName(res.move.from).c_str() + "\",\"to\":\"" +
                              chessrig::ChessEngine::sqName(res.move.to).c_str() + "\"}";
                emitLine(json);
                if (!engine.drawClaim().empty()) emitEvent("can_claim_draw", engine.drawClaim());
                ledState = LedState::COMMITTED_FLASH;
                flashUntilMs = millis() + 180;
                break;
            }
            case chessrig::ScanDeltaResult::Status::MOVE_TAKEN_BACK:
                lastIllegal = false;
                emitLine(String("{\"undo\":\"") + res.undone.c_str() + "\"}");
                ledState = restingLed();
                break;
            case chessrig::ScanDeltaResult::Status::LIFTED_PENDING:
                ledState = LedState::LIFTED;
                break;
            case chessrig::ScanDeltaResult::Status::ILLEGAL_POSITION:
                lastIllegal = true;
                emitLine(String("{\"illegal\":\"") + res.message.c_str() + "\"}");
                ledState = LedState::ILLEGAL;
                break;
            case chessrig::ScanDeltaResult::Status::UNCHANGED:
                // Piece put back where it came from, or a wrong position corrected: show whose turn it is again
                if (lastIllegal || ledState == LedState::LIFTED) {
                    lastIllegal = false;
                    ledState = restingLed();
                }
                break;
            default:
                break;
        }
    }
    delay(20);
}
