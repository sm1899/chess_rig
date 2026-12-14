#pragma once

#include <stdint.h>
#include <string>
#include <vector>

namespace chessrig {

enum class Color : uint8_t { NONE = 0, WHITE = 1, BLACK = 2 };

enum class PieceType : uint8_t {
    EMPTY = 0,
    PAWN = 1,
    KNIGHT = 2,
    BISHOP = 3,
    ROOK = 4,
    QUEEN = 5,
    KING = 6
};

struct Piece {
    Color color = Color::NONE;
    PieceType type = PieceType::EMPTY;

    bool isEmpty() const { return type == PieceType::EMPTY; }
};

struct Move {
    uint8_t from = 0; // 0..63, sq = rank*8 + file (a1=0, h1=7, a8=56, h8=63)
    uint8_t to = 0;
    PieceType promo = PieceType::EMPTY;
    bool isCapture = false;
    bool isEnPassant = false;
    bool isCastleKing = false;
    bool isCastleQueen = false;
    std::string san;
};

struct ScanDeltaResult {
    enum class Status : uint8_t {
        UNCHANGED = 0,
        LIFTED_PENDING,     // Piece(s) lifted, waiting for placement
        MOVE_COMMITTED,     // Valid move recognized & applied
        ILLEGAL_POSITION,   // Observed board does not match any legal move
        START_RESET         // Standard starting position detected
    };

    Status status = Status::UNCHANGED;
    Move move;
    uint8_t errorSquare = 255;
    std::string message;
};

class ChessEngine {
public:
    ChessEngine();
    void reset();

    const Piece& at(uint8_t sq) const { return board_[sq]; }
    Color turn() const { return turn_; }
    int fullmoveNumber() const { return fullmove_; }
    bool isGameOver() const { return gameOver_; }
    std::string gameResult() const { return result_; }
    const std::vector<std::string>& moveHistorySan() const { return historySan_; }

    std::vector<Move> generateLegalMoves() const;
    bool isKingInCheck(Color side) const;
    bool applyMove(const Move& m);

    // Compare observed 64-square sensor colors (NONE/WHITE/BLACK, or WHITE for generic occupied)
    // against current chess state. If polarityAgnostic=true, treats any non-NONE as occupied.
    ScanDeltaResult evaluateObservedSensors(const Color observed[64], bool polarityAgnostic = false);

    // Check if observed sensors match standard starting rank layout
    static bool matchesStartPosition(const Color observed[64], bool polarityAgnostic = false);
    static std::string sqName(uint8_t sq);

private:
    Piece board_[64];
    Color turn_ = Color::WHITE;
    uint8_t castling_ = 0x0F; // bit 0:WK, 1:WQ, 2:BK, 3:BQ
    int8_t epSquare_ = -1;
    int halfmove_ = 0;
    int fullmove_ = 1;
    bool gameOver_ = false;
    std::string result_;
    std::vector<std::string> historySan_;

    std::vector<Move> generatePseudoLegal() const;
    bool isSquareAttacked(uint8_t sq, Color bySide) const;
    std::string formatSan(const Move& m, const std::vector<Move>& allLegal) const;
};

} // namespace chessrig
