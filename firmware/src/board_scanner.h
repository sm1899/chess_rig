#pragma once

#include <Arduino.h>
#include <Adafruit_ADS1X15.h>
#include <Wire.h>
#include "chess_engine.h"

namespace chessrig {

// Safe GPIOs on ESP32-S3 boards with 8 MB PSRAM, N8R8 or N16R8 (avoids GPIO 33-37 Octal PSRAM & strapping pins)
constexpr int PIN_MUX_S0 = 4;
constexpr int PIN_MUX_S1 = 5;
constexpr int PIN_MUX_S2 = 6;
constexpr int PIN_MUX_S3 = 7;
constexpr int PIN_I2C_SDA = 8;
constexpr int PIN_I2C_SCL = 9;
constexpr int PIN_STATUS_LED = 10; // Drives J6.9 (LED_SIG -> 330R -> J8 -> 20 mm LilyPad WS2812)

// Channel mapping matching tile_4x4.kicad_pcb (sq_map):
// kChannelMap[r][c] gives CD74HC4067 channel (0..15) for row r (0=top..3=bottom) and col c (0=left..3=right).
constexpr uint8_t kTileChannelMap[4][4] = {
    { 1,  0, 15, 14 }, // r=0
    { 3,  2, 13, 12 }, // r=1
    { 5,  4, 11, 10 }, // r=2
    { 7,  6,  9,  8 }, // r=3
};

class BoardScanner {
public:
    // Threshold in ADC counts (~0.125 mV per count at GAIN_ONE +/-4.096V).
    // Estimate, not yet measured, for a 10x1.5 mm N35 magnet centred 7.5 to 8.5 mm above the sensor (4 mm top, 2 mm spacer,
    // felt): 1900 to 2800 counts (~240 to 350 mV).
    // 500 counts is reached about 8 mm off centre, so a neighbouring square or electrical noise does not count as a piece.
    int16_t thresholdCounts = 500; // ~62 mV default threshold
    bool whitePositiveDelta = false; // 49E with its printed face up drops (<Vcc/2) on North-down magnets; flip if South-down

    bool begin() {
        pinMode(PIN_MUX_S0, OUTPUT);
        pinMode(PIN_MUX_S1, OUTPUT);
        pinMode(PIN_MUX_S2, OUTPUT);
        pinMode(PIN_MUX_S3, OUTPUT);
        Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
        Wire.setClock(400000);
        if (!ads_.begin(0x48, &Wire)) {
            return false;
        }
        ads_.setGain(GAIN_ONE); // +/- 4.096V (0.125 mV/LSB)
        ads_.setDataRate(RATE_ADS1115_860SPS);
        return true;
    }

    void calibrateEmptyBoard() {
        int32_t acc[64] = {0};
        constexpr int kSamples = 4;
        for (int s = 0; s < kSamples; ++s) {
            scanRaw(raw_);
            for (int i = 0; i < 64; ++i) acc[i] += raw_[i];
        }
        for (int i = 0; i < 64; ++i) {
            baseline_[i] = static_cast<int16_t>(acc[i] / kSamples);
        }
    }

    // Scan all 64 squares: loops mux address ch = 0..15, reading all 4 ADS1115 channels per address.
    void scanRaw(int16_t outRaw[64]) {
        for (uint8_t r = 0; r < 4; ++r) {
            for (uint8_t c = 0; c < 4; ++c) {
                uint8_t ch = kTileChannelMap[r][c];
                selectMux(ch);
                delayMicroseconds(25); // Settle CD74HC4067 + OH49E output

                // Tile 0 (Top-Left: files a..d, ranks 8..5)
                outRaw[(7 - r) * 8 + c] = ads_.readADC_SingleEnded(0);
                // Tile 1 (Top-Right: files e..h, ranks 8..5)
                outRaw[(7 - r) * 8 + (4 + c)] = ads_.readADC_SingleEnded(1);
                // Tile 2 (Bottom-Left: files a..d, ranks 4..1)
                outRaw[(3 - r) * 8 + c] = ads_.readADC_SingleEnded(2);
                // Tile 3 (Bottom-Right: files e..h, ranks 4..1)
                outRaw[(3 - r) * 8 + (4 + c)] = ads_.readADC_SingleEnded(3);
            }
        }
    }

    void scanBoard(Color outColors[64]) {
        scanRaw(raw_);
        for (int i = 0; i < 64; ++i) {
            int16_t delta = raw_[i] - baseline_[i];
            if (delta > thresholdCounts) {
                outColors[i] = whitePositiveDelta ? Color::WHITE : Color::BLACK;
            } else if (delta < -thresholdCounts) {
                outColors[i] = whitePositiveDelta ? Color::BLACK : Color::WHITE;
            } else {
                outColors[i] = Color::NONE;
            }
        }
    }

    const int16_t* lastRaw() const { return raw_; }
    const int16_t* baseline() const { return baseline_; }

private:
    Adafruit_ADS1115 ads_;
    int16_t baseline_[64] = {0};
    int16_t raw_[64] = {0};

    static void selectMux(uint8_t ch) {
        digitalWrite(PIN_MUX_S0, (ch >> 0) & 1);
        digitalWrite(PIN_MUX_S1, (ch >> 1) & 1);
        digitalWrite(PIN_MUX_S2, (ch >> 2) & 1);
        digitalWrite(PIN_MUX_S3, (ch >> 3) & 1);
    }
};

} // namespace chessrig
