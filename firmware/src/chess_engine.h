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
        LIFTED_PENDING,     // Piece(s) lifted, or castling or en passant half done
        MOVE_COMMITTED,     // Valid move recognized & applied
        MOVE_CORRECTED,     // The last move went on: `undone` was replaced by `move`
        MOVE_TAKEN_BACK,    // The last move, `undone`, was put back
        ILLEGAL_POSITION,   // Observed board does not match any legal move
        START_RESET         // Standard starting position detected
    };

    Status status = Status::UNCHANGED;
    Move move;
    std::string undone;
    uint8_t errorSquare = 255;
    std::string message;
};

// One position and the rules for moving on from it. Kept small, because it is copied for every move that is tried.
class Position {
public:
    void reset();

    const Piece& at(uint8_t sq) const { return board_[sq]; }
    Color turn() const { return turn_; }
    int fullmoveNumber() const { return fullmove_; }
    int halfmoveClock() const { return halfmove_; } // Half-moves since the last capture or pawn move

    std::vector<Move> legalMoves() const;
    bool isKingInCheck(Color side) const;
    std::string formatSan(const Move& m, const std::vector<Move>& allLegal) const;
    void play(const Move& m); // m must come from legalMoves()

    bool hasInsufficientMaterial() const; // Neither side could ever give mate
    uint64_t key() const;                 // Equal for positions that count as repeated

private:
    Piece board_[64];
    Color turn_ = Color::WHITE;
    uint8_t castling_ = 0x0F; // bit 0:WK, 1:WQ, 2:BK, 3:BQ
    int8_t epSquare_ = -1;
    int halfmove_ = 0;
    int fullmove_ = 1;

    std::vector<Move> pseudoLegalMoves() const;
    bool isSquareAttacked(uint8_t sq, Color bySide) const;
};

class ChessEngine {
public:
    ChessEngine();
    void reset();

    const Piece& at(uint8_t sq) const { return pos_.at(sq); }
    Color turn() const { return pos_.turn(); }
    int fullmoveNumber() const { return pos_.fullmoveNumber(); }
    bool isGameOver() const { return !endReason_.empty(); }
    std::string gameResult() const { return result_; }
    std::string endReason() const { return endReason_; } // "checkmate", "stalemate", "insufficient material", ...
    std::string drawClaim() const { return drawClaim_; } // Draw that may be claimed after the last move, or empty
    const std::vector<std::string>& moveHistorySan() const { return historySan_; }

    std::vector<Move> generateLegalMoves() const;
    bool isKingInCheck(Color side) const { return pos_.isKingInCheck(side); }
    bool applyMove(const Move& m);
    bool takeBack(); // Undoes the last move, one step only

    // Compare observed 64-square sensor colors (NONE/WHITE/BLACK, or WHITE for generic occupied)
    // against current chess state. If polarityAgnostic=true, treats any non-NONE as occupied.
    ScanDeltaResult evaluateObservedSensors(const Color observed[64], bool polarityAgnostic = false);

    // Check if observed sensors match standard starting rank layout
    static bool matchesStartPosition(const Color observed[64], bool polarityAgnostic = false);
    static std::string sqName(uint8_t sq);

private:
    Position pos_;
    Position previous_; // Before the last move
    bool canTakeBack_ = false;
    std::vector<uint64_t> keys_; // Every position of this game, for counting repetitions
    std::string result_;
    std::string endReason_;
    std::string drawClaim_;
    std::vector<std::string> historySan_;

    void checkGameEnd();
};

} // namespace chessrig
