#include "chess_engine.h"

#include <algorithm>
#include <cstdlib>

namespace chessrig {

namespace {

inline int rankOf(uint8_t sq) { return sq >> 3; }
inline int fileOf(uint8_t sq) { return sq & 7; }
inline uint8_t makeSq(int r, int f) { return static_cast<uint8_t>((r << 3) | f); }
inline Color opp(Color c) { return c == Color::WHITE ? Color::BLACK : Color::WHITE; }

char pieceLetter(PieceType t) {
    switch (t) {
        case PieceType::KNIGHT: return 'N';
        case PieceType::BISHOP: return 'B';
        case PieceType::ROOK:   return 'R';
        case PieceType::QUEEN:  return 'Q';
        case PieceType::KING:   return 'K';
        default:                return '\0';
    }
}

} // namespace

ChessEngine::ChessEngine() { reset(); }

std::string ChessEngine::sqName(uint8_t sq) {
    if (sq >= 64) return "??";
    char buf[3] = {static_cast<char>('a' + fileOf(sq)), static_cast<char>('1' + rankOf(sq)), '\0'};
    return std::string(buf);
}

void ChessEngine::reset() {
    for (int i = 0; i < 64; ++i) {
        board_[i] = Piece{};
    }
    const PieceType backRank[8] = {
        PieceType::ROOK, PieceType::KNIGHT, PieceType::BISHOP, PieceType::QUEEN,
        PieceType::KING, PieceType::BISHOP, PieceType::KNIGHT, PieceType::ROOK
    };
    for (int f = 0; f < 8; ++f) {
        board_[makeSq(0, f)] = {Color::WHITE, backRank[f]};
        board_[makeSq(1, f)] = {Color::WHITE, PieceType::PAWN};
        board_[makeSq(6, f)] = {Color::BLACK, PieceType::PAWN};
        board_[makeSq(7, f)] = {Color::BLACK, backRank[f]};
    }
    turn_ = Color::WHITE;
    castling_ = 0x0F;
    epSquare_ = -1;
    halfmove_ = 0;
    fullmove_ = 1;
    gameOver_ = false;
    result_.clear();
    historySan_.clear();
}

bool ChessEngine::isSquareAttacked(uint8_t sq, Color bySide) const {
    const int r = rankOf(sq);
    const int f = fileOf(sq);

    // Pawns
    int pawnDir = (bySide == Color::WHITE) ? -1 : 1;
    for (int df : {-1, 1}) {
        int pr = r + pawnDir, pf = f + df;
        if (pr >= 0 && pr < 8 && pf >= 0 && pf < 8) {
            const Piece& p = board_[makeSq(pr, pf)];
            if (p.color == bySide && p.type == PieceType::PAWN) return true;
        }
    }

    // Knights
    static const int kDr[8] = {-2, -2, -1, -1, 1, 1, 2, 2};
    static const int kDf[8] = {-1, 1, -2, 2, -2, 2, -1, 1};
    for (int i = 0; i < 8; ++i) {
        int nr = r + kDr[i], nf = f + kDf[i];
        if (nr >= 0 && nr < 8 && nf >= 0 && nf < 8) {
            const Piece& p = board_[makeSq(nr, nf)];
            if (p.color == bySide && p.type == PieceType::KNIGHT) return true;
        }
    }

    // Kings
    for (int dr = -1; dr <= 1; ++dr) {
        for (int df = -1; df <= 1; ++df) {
            if (dr == 0 && df == 0) continue;
            int kr = r + dr, kf = f + df;
            if (kr >= 0 && kr < 8 && kf >= 0 && kf < 8) {
                const Piece& p = board_[makeSq(kr, kf)];
                if (p.color == bySide && p.type == PieceType::KING) return true;
            }
        }
    }

    // Rook / Queen rays
    static const int ortho[4][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
    for (auto& d : ortho) {
        int cr = r + d[0], cf = f + d[1];
        while (cr >= 0 && cr < 8 && cf >= 0 && cf < 8) {
            const Piece& p = board_[makeSq(cr, cf)];
            if (!p.isEmpty()) {
                if (p.color == bySide && (p.type == PieceType::ROOK || p.type == PieceType::QUEEN)) return true;
                break;
            }
            cr += d[0];
            cf += d[1];
        }
    }

    // Bishop / Queen rays
    static const int diag[4][2] = {{1, 1}, {1, -1}, {-1, 1}, {-1, -1}};
    for (auto& d : diag) {
        int cr = r + d[0], cf = f + d[1];
        while (cr >= 0 && cr < 8 && cf >= 0 && cf < 8) {
            const Piece& p = board_[makeSq(cr, cf)];
            if (!p.isEmpty()) {
                if (p.color == bySide && (p.type == PieceType::BISHOP || p.type == PieceType::QUEEN)) return true;
                break;
            }
            cr += d[0];
            cf += d[1];
        }
    }

    return false;
}

bool ChessEngine::isKingInCheck(Color side) const {
    for (uint8_t sq = 0; sq < 64; ++sq) {
        if (board_[sq].color == side && board_[sq].type == PieceType::KING) {
            return isSquareAttacked(sq, opp(side));
        }
    }
    return false;
}

std::vector<Move> ChessEngine::generatePseudoLegal() const {
    std::vector<Move> moves;
    const Color us = turn_;
    const Color them = opp(us);

    for (uint8_t sq = 0; sq < 64; ++sq) {
        const Piece& p = board_[sq];
        if (p.color != us) continue;
        const int r = rankOf(sq), f = fileOf(sq);

        if (p.type == PieceType::PAWN) {
            const int dir = (us == Color::WHITE) ? 1 : -1;
            const int startRank = (us == Color::WHITE) ? 1 : 6;
            const int promoRank = (us == Color::WHITE) ? 7 : 0;

            int r1 = r + dir;
            if (r1 >= 0 && r1 < 8 && board_[makeSq(r1, f)].isEmpty()) {
                if (r1 == promoRank) {
                    for (PieceType pt : {PieceType::QUEEN, PieceType::ROOK, PieceType::BISHOP, PieceType::KNIGHT}) {
                        moves.push_back({sq, makeSq(r1, f), pt, false, false, false, false, ""});
                    }
                } else {
                    moves.push_back({sq, makeSq(r1, f), PieceType::EMPTY, false, false, false, false, ""});
                    if (r == startRank) {
                        int r2 = r + 2 * dir;
                        if (board_[makeSq(r2, f)].isEmpty()) {
                            moves.push_back({sq, makeSq(r2, f), PieceType::EMPTY, false, false, false, false, ""});
                        }
                    }
                }
            }
            for (int df : {-1, 1}) {
                int cf = f + df;
                if (cf < 0 || cf >= 8 || r1 < 0 || r1 >= 8) continue;
                uint8_t dst = makeSq(r1, cf);
                if (board_[dst].color == them) {
                    if (r1 == promoRank) {
                        for (PieceType pt : {PieceType::QUEEN, PieceType::ROOK, PieceType::BISHOP, PieceType::KNIGHT}) {
                            moves.push_back({sq, dst, pt, true, false, false, false, ""});
                        }
                    } else {
                        moves.push_back({sq, dst, PieceType::EMPTY, true, false, false, false, ""});
                    }
                } else if (epSquare_ == static_cast<int8_t>(dst)) {
                    moves.push_back({sq, dst, PieceType::EMPTY, true, true, false, false, ""});
                }
            }
        } else if (p.type == PieceType::KNIGHT) {
            static const int kDr[8] = {-2, -2, -1, -1, 1, 1, 2, 2};
            static const int kDf[8] = {-1, 1, -2, 2, -2, 2, -1, 1};
            for (int i = 0; i < 8; ++i) {
                int nr = r + kDr[i], nf = f + kDf[i];
                if (nr < 0 || nr >= 8 || nf < 0 || nf >= 8) continue;
                uint8_t dst = makeSq(nr, nf);
                if (board_[dst].color != us) {
                    moves.push_back({sq, dst, PieceType::EMPTY, !board_[dst].isEmpty(), false, false, false, ""});
                }
            }
        } else if (p.type == PieceType::KING) {
            for (int dr = -1; dr <= 1; ++dr) {
                for (int df = -1; df <= 1; ++df) {
                    if (dr == 0 && df == 0) continue;
                    int nr = r + dr, nf = f + df;
                    if (nr < 0 || nr >= 8 || nf < 0 || nf >= 8) continue;
                    uint8_t dst = makeSq(nr, nf);
                    if (board_[dst].color != us) {
                        moves.push_back({sq, dst, PieceType::EMPTY, !board_[dst].isEmpty(), false, false, false, ""});
                    }
                }
            }
            // Castling
            if (us == Color::WHITE && sq == makeSq(0, 4)) {
                if ((castling_ & 0x01) && board_[makeSq(0, 5)].isEmpty() && board_[makeSq(0, 6)].isEmpty() &&
                    board_[makeSq(0, 7)].color == Color::WHITE && board_[makeSq(0, 7)].type == PieceType::ROOK &&
                    !isSquareAttacked(makeSq(0, 4), them) && !isSquareAttacked(makeSq(0, 5), them) && !isSquareAttacked(makeSq(0, 6), them)) {
                    moves.push_back({sq, makeSq(0, 6), PieceType::EMPTY, false, false, true, false, ""});
                }
                if ((castling_ & 0x02) && board_[makeSq(0, 3)].isEmpty() && board_[makeSq(0, 2)].isEmpty() && board_[makeSq(0, 1)].isEmpty() &&
                    board_[makeSq(0, 0)].color == Color::WHITE && board_[makeSq(0, 0)].type == PieceType::ROOK &&
                    !isSquareAttacked(makeSq(0, 4), them) && !isSquareAttacked(makeSq(0, 3), them) && !isSquareAttacked(makeSq(0, 2), them)) {
                    moves.push_back({sq, makeSq(0, 2), PieceType::EMPTY, false, false, false, true, ""});
                }
            } else if (us == Color::BLACK && sq == makeSq(7, 4)) {
                if ((castling_ & 0x04) && board_[makeSq(7, 5)].isEmpty() && board_[makeSq(7, 6)].isEmpty() &&
                    board_[makeSq(7, 7)].color == Color::BLACK && board_[makeSq(7, 7)].type == PieceType::ROOK &&
                    !isSquareAttacked(makeSq(7, 4), them) && !isSquareAttacked(makeSq(7, 5), them) && !isSquareAttacked(makeSq(7, 6), them)) {
                    moves.push_back({sq, makeSq(7, 6), PieceType::EMPTY, false, false, true, false, ""});
                }
                if ((castling_ & 0x08) && board_[makeSq(7, 3)].isEmpty() && board_[makeSq(7, 2)].isEmpty() && board_[makeSq(7, 1)].isEmpty() &&
                    board_[makeSq(7, 0)].color == Color::BLACK && board_[makeSq(7, 0)].type == PieceType::ROOK &&
                    !isSquareAttacked(makeSq(7, 4), them) && !isSquareAttacked(makeSq(7, 3), them) && !isSquareAttacked(makeSq(7, 2), them)) {
                    moves.push_back({sq, makeSq(7, 2), PieceType::EMPTY, false, false, false, true, ""});
                }
            }
        } else {
            static const int dirs[8][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}, {1, 1}, {1, -1}, {-1, 1}, {-1, -1}};
            int startD = (p.type == PieceType::BISHOP) ? 4 : 0;
            int endD = (p.type == PieceType::ROOK) ? 4 : 8;
            for (int d = startD; d < endD; ++d) {
                int cr = r + dirs[d][0], cf = f + dirs[d][1];
                while (cr >= 0 && cr < 8 && cf >= 0 && cf < 8) {
                    uint8_t dst = makeSq(cr, cf);
                    if (board_[dst].isEmpty()) {
                        moves.push_back({sq, dst, PieceType::EMPTY, false, false, false, false, ""});
                    } else {
                        if (board_[dst].color == them) {
                            moves.push_back({sq, dst, PieceType::EMPTY, true, false, false, false, ""});
                        }
                        break;
                    }
                    cr += dirs[d][0];
                    cf += dirs[d][1];
                }
            }
        }
    }
    return moves;
}

std::vector<Move> ChessEngine::generateLegalMoves() const {
    std::vector<Move> legal;
    if (gameOver_) return legal;
    const Color us = turn_;
    for (const Move& m : generatePseudoLegal()) {
        ChessEngine copy = *this;
        // Apply raw move on copy without recursion
        Piece moving = copy.board_[m.from];
        copy.board_[m.to] = moving;
        copy.board_[m.from] = Piece{};
        if (m.promo != PieceType::EMPTY) copy.board_[m.to].type = m.promo;
        if (m.isEnPassant) {
            int capR = (us == Color::WHITE) ? rankOf(m.to) - 1 : rankOf(m.to) + 1;
            copy.board_[makeSq(capR, fileOf(m.to))] = Piece{};
        }
        if (m.isCastleKing) {
            int rr = rankOf(m.from);
            copy.board_[makeSq(rr, 5)] = copy.board_[makeSq(rr, 7)];
            copy.board_[makeSq(rr, 7)] = Piece{};
        } else if (m.isCastleQueen) {
            int rr = rankOf(m.from);
            copy.board_[makeSq(rr, 3)] = copy.board_[makeSq(rr, 0)];
            copy.board_[makeSq(rr, 0)] = Piece{};
        }
        if (!copy.isKingInCheck(us)) {
            legal.push_back(m);
        }
    }
    return legal;
}

std::string ChessEngine::formatSan(const Move& m, const std::vector<Move>& allLegal) const {
    if (m.isCastleKing) return "O-O";
    if (m.isCastleQueen) return "O-O-O";
    const Piece& moving = board_[m.from];
    std::string out;
    if (moving.type != PieceType::PAWN) {
        out.push_back(pieceLetter(moving.type));
        bool sameFile = false, sameRank = false, ambig = false;
        for (const Move& o : allLegal) {
            if (o.from != m.from && o.to == m.to && board_[o.from].type == moving.type) {
                ambig = true;
                if (fileOf(o.from) == fileOf(m.from)) sameFile = true;
                if (rankOf(o.from) == rankOf(m.from)) sameRank = true;
            }
        }
        if (ambig) {
            if (!sameFile) out.push_back(static_cast<char>('a' + fileOf(m.from)));
            else if (!sameRank) out.push_back(static_cast<char>('1' + rankOf(m.from)));
            else {
                out.push_back(static_cast<char>('a' + fileOf(m.from)));
                out.push_back(static_cast<char>('1' + rankOf(m.from)));
            }
        }
    } else if (m.isCapture) {
        out.push_back(static_cast<char>('a' + fileOf(m.from)));
    }
    if (m.isCapture) out.push_back('x');
    out += sqName(m.to);
    if (m.promo != PieceType::EMPTY) {
        out.push_back('=');
        out.push_back(pieceLetter(m.promo));
    }
    return out;
}

bool ChessEngine::applyMove(const Move& m) {
    auto legal = generateLegalMoves();
    for (const Move& cand : legal) {
        if (cand.from == m.from && cand.to == m.to && cand.promo == m.promo) {
            std::string san = formatSan(cand, legal);
            Piece moving = board_[cand.from];
            board_[cand.to] = moving;
            board_[cand.from] = Piece{};
            if (cand.promo != PieceType::EMPTY) board_[cand.to].type = cand.promo;
            if (cand.isEnPassant) {
                int capR = (turn_ == Color::WHITE) ? rankOf(cand.to) - 1 : rankOf(cand.to) + 1;
                board_[makeSq(capR, fileOf(cand.to))] = Piece{};
            }
            if (cand.isCastleKing) {
                int rr = rankOf(cand.from);
                board_[makeSq(rr, 5)] = board_[makeSq(rr, 7)];
                board_[makeSq(rr, 7)] = Piece{};
            } else if (cand.isCastleQueen) {
                int rr = rankOf(cand.from);
                board_[makeSq(rr, 3)] = board_[makeSq(rr, 0)];
                board_[makeSq(rr, 0)] = Piece{};
            }

            // Update castling rights
            if (moving.type == PieceType::KING) {
                if (turn_ == Color::WHITE) castling_ &= ~0x03;
                else castling_ &= ~0x0C;
            }
            if (cand.from == makeSq(0, 0) || cand.to == makeSq(0, 0)) castling_ &= ~0x02;
            if (cand.from == makeSq(0, 7) || cand.to == makeSq(0, 7)) castling_ &= ~0x01;
            if (cand.from == makeSq(7, 0) || cand.to == makeSq(7, 0)) castling_ &= ~0x08;
            if (cand.from == makeSq(7, 7) || cand.to == makeSq(7, 7)) castling_ &= ~0x04;

            // En passant square
            if (moving.type == PieceType::PAWN && std::abs(rankOf(cand.to) - rankOf(cand.from)) == 2) {
                epSquare_ = static_cast<int8_t>(makeSq((rankOf(cand.from) + rankOf(cand.to)) / 2, fileOf(cand.from)));
            } else {
                epSquare_ = -1;
            }

            if (moving.type == PieceType::PAWN || cand.isCapture) halfmove_ = 0;
            else ++halfmove_;

            if (turn_ == Color::BLACK) ++fullmove_;
            turn_ = opp(turn_);

            auto nextLegal = generateLegalMoves();
            bool inCheck = isKingInCheck(turn_);
            if (nextLegal.empty()) {
                gameOver_ = true;
                if (inCheck) {
                    san.push_back('#');
                    result_ = (turn_ == Color::BLACK) ? "1-0" : "0-1";
                } else {
                    result_ = "1/2-1/2";
                }
            } else if (inCheck) {
                san.push_back('+');
            }
            historySan_.push_back(san);
            return true;
        }
    }
    return false;
}

bool ChessEngine::matchesStartPosition(const Color observed[64], bool polarityAgnostic) {
    for (int r = 0; r < 8; ++r) {
        for (int f = 0; f < 8; ++f) {
            Color c = observed[makeSq(r, f)];
            if (r <= 1) {
                if (c == Color::NONE || (!polarityAgnostic && c != Color::WHITE)) return false;
            } else if (r >= 6) {
                if (c == Color::NONE || (!polarityAgnostic && c != Color::BLACK)) return false;
            } else {
                if (c != Color::NONE) return false;
            }
        }
    }
    return true;
}

ScanDeltaResult ChessEngine::evaluateObservedSensors(const Color observed[64], bool polarityAgnostic) {
    ScanDeltaResult res;

    auto colorMatches = [&](const Piece& p, Color obs) -> bool {
        if (p.isEmpty()) return obs == Color::NONE;
        if (obs == Color::NONE) return false;
        return polarityAgnostic ? true : (p.color == obs);
    };

    // 1. Check if observed matches current board exactly
    int diffCount = 0;
    int missingFromOwn = 0;
    int extraOccupied = 0;
    uint8_t firstDiffSq = 255;
    for (uint8_t sq = 0; sq < 64; ++sq) {
        if (!colorMatches(board_[sq], observed[sq])) {
            ++diffCount;
            if (firstDiffSq == 255) firstDiffSq = sq;
            if (!board_[sq].isEmpty() && observed[sq] == Color::NONE) ++missingFromOwn;
            if (board_[sq].isEmpty() && observed[sq] != Color::NONE) ++extraOccupied;
        }
    }
    if (diffCount == 0) {
        res.status = ScanDeltaResult::Status::UNCHANGED;
        return res;
    }

    // 2. Check every legal move to see if resulting board matches observed
    // (For promotion, default to Queen if multiple promos result in identical occupancy/color)
    auto legal = generateLegalMoves();
    for (const Move& m : legal) {
        if (m.promo != PieceType::EMPTY && m.promo != PieceType::QUEEN) continue;
        ChessEngine trial = *this;
        trial.applyMove(m);
        bool match = true;
        for (uint8_t sq = 0; sq < 64; ++sq) {
            if (!colorMatches(trial.board_[sq], observed[sq])) {
                match = false;
                break;
            }
        }
        if (match) {
            applyMove(m);
            res.status = ScanDeltaResult::Status::MOVE_COMMITTED;
            res.move = m;
            res.move.san = historySan_.back();
            res.message = res.move.san;
            return res;
        }
    }

    // 3. Check if pieces are merely lifted mid-move or castling in either order (King-first or Rook-first)
    if (extraOccupied == 0 && missingFromOwn >= 1 && missingFromOwn <= 2) {
        res.status = ScanDeltaResult::Status::LIFTED_PENDING;
        res.message = "Lifted...";
        return res;
    }
    for (const Move& m : legal) {
        if (!m.isCastleKing && !m.isCastleQueen) continue;
        int rr = rankOf(m.from);
        uint8_t rookFrom = makeSq(rr, m.isCastleKing ? 7 : 0);
        uint8_t rookTo = makeSq(rr, m.isCastleKing ? 5 : 3);
        Color expected = turn_;
        // King already placed on m.to while Rook is lifted or still on rookFrom; OR Rook already on rookTo while King is on m.from or lifted
        bool kPlacedFirst = (observed[m.from] == Color::NONE &&
                             observed[m.to] == (polarityAgnostic ? observed[m.to] : expected) &&
                             observed[m.to] != Color::NONE &&
                             (observed[rookFrom] == expected || observed[rookFrom] == Color::NONE) &&
                             observed[rookTo] == Color::NONE);
        bool rPlacedFirst = (observed[rookFrom] == Color::NONE &&
                             observed[rookTo] == (polarityAgnostic ? observed[rookTo] : expected) &&
                             observed[rookTo] != Color::NONE &&
                             (observed[m.from] == expected || observed[m.from] == Color::NONE) &&
                             observed[m.to] == Color::NONE);
        if (kPlacedFirst || rPlacedFirst) {
            // Confirm no unrelated squares differ outside the 4 castling squares
            bool otherClean = true;
            for (uint8_t sq = 0; sq < 64; ++sq) {
                if (sq == m.from || sq == m.to || sq == rookFrom || sq == rookTo) continue;
                if (!colorMatches(board_[sq], observed[sq])) { otherClean = false; break; }
            }
            if (otherClean) {
                res.status = ScanDeltaResult::Status::LIFTED_PENDING;
                res.message = "Castling...";
                return res;
            }
        }
    }

    // 4. Otherwise flag illegal move / misplaced piece!
    res.status = ScanDeltaResult::Status::ILLEGAL_POSITION;
    res.errorSquare = firstDiffSq;
    res.message = "Illegal move at " + sqName(firstDiffSq);
    return res;
}

} // namespace chessrig
