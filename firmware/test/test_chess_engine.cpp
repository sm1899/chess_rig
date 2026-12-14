#include "../src/chess_engine.h"

#include <cassert>
#include <iostream>

using namespace chessrig;

static uint8_t sq(char file, char rank) {
    return static_cast<uint8_t>(((rank - '1') << 3) | (file - 'a'));
}

static void fillObservedFromEngine(const ChessEngine& eng, Color obs[64]) {
    for (uint8_t i = 0; i < 64; ++i) {
        obs[i] = eng.at(i).color;
    }
}

int main() {
    ChessEngine eng;
    assert(eng.generateLegalMoves().size() == 20);

    Color obs[64];
    fillObservedFromEngine(eng, obs);
    assert(ChessEngine::matchesStartPosition(obs, false));

    // 1. Lift e2 pawn -> LIFTED_PENDING
    obs[sq('e', '2')] = Color::NONE;
    auto r1 = eng.evaluateObservedSensors(obs, false);
    assert(r1.status == ScanDeltaResult::Status::LIFTED_PENDING);

    // 2. Illegal drop on e5 -> ILLEGAL_POSITION
    obs[sq('e', '5')] = Color::WHITE;
    auto r2 = eng.evaluateObservedSensors(obs, false);
    assert(r2.status == ScanDeltaResult::Status::ILLEGAL_POSITION);

    // 3. Return to e2 and place legally on e4 -> MOVE_COMMITTED ("e4")
    obs[sq('e', '5')] = Color::NONE;
    obs[sq('e', '4')] = Color::WHITE;
    auto r3 = eng.evaluateObservedSensors(obs, false);
    assert(r3.status == ScanDeltaResult::Status::MOVE_COMMITTED);
    assert(r3.move.san == "e4");

    // 4. Black plays d5, White captures exd5 (polarity-agnostic mode check too)
    obs[sq('d', '7')] = Color::NONE;
    obs[sq('d', '5')] = Color::BLACK;
    auto r4 = eng.evaluateObservedSensors(obs, true);
    assert(r4.status == ScanDeltaResult::Status::MOVE_COMMITTED);
    assert(r4.move.san == "d5");

    obs[sq('e', '4')] = Color::NONE;
    obs[sq('d', '5')] = Color::WHITE;
    auto r5 = eng.evaluateObservedSensors(obs, false);
    assert(r5.status == ScanDeltaResult::Status::MOVE_COMMITTED);
    assert(r5.move.san == "exd5");

    // 5. Reset & test Fool's Mate (1. f3 e5 2. g4 Qh4#)
    eng.reset();
    assert(eng.applyMove({sq('f', '2'), sq('f', '3'), PieceType::EMPTY}));
    assert(eng.applyMove({sq('e', '7'), sq('e', '5'), PieceType::EMPTY}));
    assert(eng.applyMove({sq('g', '2'), sq('g', '4'), PieceType::EMPTY}));
    assert(eng.applyMove({sq('d', '8'), sq('h', '4'), PieceType::EMPTY}));
    assert(eng.isGameOver());
    assert(eng.gameResult() == "0-1");
    assert(eng.moveHistorySan().back() == "Qh4#");

    // 6. Test Castling + En Passant
    eng.reset();
    assert(eng.applyMove({sq('e', '2'), sq('e', '4'), PieceType::EMPTY}));
    assert(eng.applyMove({sq('a', '7'), sq('a', '6'), PieceType::EMPTY}));
    assert(eng.applyMove({sq('g', '1'), sq('f', '3'), PieceType::EMPTY}));
    assert(eng.applyMove({sq('b', '7'), sq('b', '6'), PieceType::EMPTY}));
    assert(eng.applyMove({sq('f', '1'), sq('c', '4'), PieceType::EMPTY}));
    assert(eng.applyMove({sq('c', '7'), sq('c', '6'), PieceType::EMPTY}));
    // O-O via sensor observation
    fillObservedFromEngine(eng, obs);
    obs[sq('e', '1')] = Color::NONE;
    obs[sq('h', '1')] = Color::NONE;
    obs[sq('g', '1')] = Color::WHITE;
    obs[sq('f', '1')] = Color::WHITE;
    auto rCastle = eng.evaluateObservedSensors(obs, false);
    assert(rCastle.status == ScanDeltaResult::Status::MOVE_COMMITTED);
    assert(rCastle.move.san == "O-O");

    std::cout << "All chess_engine C++ tests passed!\n";
    return 0;
}
