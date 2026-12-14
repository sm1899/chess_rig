#include "../src/chess_engine.h"

#include <cassert>
#include <initializer_list>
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

// What the sensors see after picking up the piece on `from` and putting it on `to`
static void movePiece(Color obs[64], uint8_t from, uint8_t to) {
    obs[to] = obs[from];
    obs[from] = Color::NONE;
}

static void play(ChessEngine& eng, std::initializer_list<const char*> moves) {
    for (const char* m : moves) {
        assert(eng.applyMove({sq(m[0], m[1]), sq(m[2], m[3]), PieceType::EMPTY}));
    }
}

int main() {
    using Status = ScanDeltaResult::Status;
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

    // 6. Test Castling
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

    // 7. Castling with the rook first: Rf1 is replaced by O-O once the king follows
    eng.reset();
    play(eng, {"e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5"});
    fillObservedFromEngine(eng, obs);
    movePiece(obs, sq('h', '1'), sq('f', '1'));
    assert(eng.evaluateObservedSensors(obs).move.san == "Rf1");
    obs[sq('e', '1')] = Color::NONE;
    assert(eng.evaluateObservedSensors(obs).status == Status::LIFTED_PENDING);
    obs[sq('g', '1')] = Color::WHITE;
    auto rookFirst = eng.evaluateObservedSensors(obs);
    assert(rookFirst.status == Status::MOVE_CORRECTED);
    assert(rookFirst.undone == "Rf1" && rookFirst.move.san == "O-O");
    assert(eng.moveHistorySan().size() == 7 && eng.moveHistorySan().back() == "O-O");

    // 8. A piece that stops on the way: the bishop rests on e2, then goes on to b5
    eng.reset();
    play(eng, {"e2e4", "e7e5"});
    fillObservedFromEngine(eng, obs);
    movePiece(obs, sq('f', '1'), sq('e', '2'));
    assert(eng.evaluateObservedSensors(obs).move.san == "Be2");
    movePiece(obs, sq('e', '2'), sq('b', '5'));
    auto slid = eng.evaluateObservedSensors(obs);
    assert(slid.status == Status::MOVE_CORRECTED && slid.undone == "Be2" && slid.move.san == "Bb5");
    assert(eng.moveHistorySan().size() == 3 && eng.turn() == Color::BLACK);

    // 9. A move that is put back is taken out of the game
    movePiece(obs, sq('b', '5'), sq('f', '1'));
    auto back = eng.evaluateObservedSensors(obs);
    assert(back.status == Status::MOVE_TAKEN_BACK && back.undone == "Bb5");
    assert(eng.moveHistorySan().size() == 2 && eng.turn() == Color::WHITE);

    // 10. An illegal capture is flagged, not mistaken for a lifted piece
    fillObservedFromEngine(eng, obs);
    movePiece(obs, sq('a', '1'), sq('e', '5'));
    assert(eng.evaluateObservedSensors(obs).status == Status::ILLEGAL_POSITION);

    // 11. En passant: nothing is wrong while the captured pawn is still on the board
    eng.reset();
    play(eng, {"e2e4", "a7a6", "e4e5", "d7d5"});
    fillObservedFromEngine(eng, obs);
    movePiece(obs, sq('e', '5'), sq('d', '6'));
    assert(eng.evaluateObservedSensors(obs).status == Status::LIFTED_PENDING);
    obs[sq('d', '5')] = Color::NONE;
    assert(eng.evaluateObservedSensors(obs).move.san == "exd6");

    // 12. Repetition: a claim the third time, a draw the fifth time
    eng.reset();
    for (int round = 2; round <= 5; ++round) {
        play(eng, {"g1f3", "g8f6", "f3g1", "f6g8"});
        assert(eng.drawClaim() == (round == 3 || round == 4 ? "threefold repetition" : ""));
        assert(eng.isGameOver() == (round == 5));
    }
    assert(eng.gameResult() == "1/2-1/2" && eng.endReason() == "fivefold repetition");

    std::cout << "All chess_engine C++ tests passed!\n";
    return 0;
}
