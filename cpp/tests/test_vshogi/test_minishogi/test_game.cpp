#include <set>

#include "vshogi/common/notation.hpp"
#include "vshogi/variants/minishogi.hpp"

#include <CppUTest/TestHarness.h>

namespace test_vshogi::test_minishogi
{

using namespace vshogi::minishogi;
using MT = vshogi::MoveTraits<Parameters>;
using NT = vshogi::Notation<Parameters>;

TEST_GROUP (test_minishogi_game) {
};

TEST(test_minishogi_game, dlshogi_policy_size)
{
    CHECK_EQUAL(5 * 5 * (2 * 8 + 5), Config::dlshogi_policy_size);
}

TEST(test_minishogi_game, ply)
{
    auto game = Game();
    CHECK_EQUAL(0, game.ply());
    game.apply(MT::make_move(SQ_2E, SQ_3D))
        .apply(MT::make_move(SQ_2A, SQ_3B))
        .apply(MT::make_move(SQ_1E, SQ_1B));
    CHECK_EQUAL(3, game.ply());
}

TEST(test_minishogi_game, get_board_turn_hash)
{
    auto g1 = Game("4k/5/4G/5/5 b G");
    auto g2 = Game("4k/5/4G/5/5 b GS");
    CHECK_TRUE(g1.get_zobrist_hash() != g2.get_zobrist_hash());
    CHECK_EQUAL(g1.get_board_turn_hash(), g2.get_board_turn_hash());
}

TEST(test_minishogi_game, hash_with_history)
{
    {
        std::set<vshogi::ZobristHashType> hashes{};
        auto g = Game("4k/5/5/5/4K b -");
        hashes.emplace(g.hash_with_history());
        for (auto m : {"1e1d", "1a1b", "1d1e", "1b1a"}) {
            g.apply(MT::make_move(m));
            hashes.emplace(g.hash_with_history());
        }
        CHECK_EQUAL(5u, hashes.size());
    }
    {
        std::set<vshogi::ZobristHashType> hashes{};
        auto g = Game("GGPPP/PP1K1/5/pp1k1/ggppp b -");
        hashes.emplace(g.hash_with_history());
        for (auto m : {"2b1b", "2d1d", "1b2b", "1d2d"}) {
            g.apply(MT::make_move(m));
            hashes.emplace(g.hash_with_history());
        }
        CHECK_EQUAL(5u, hashes.size());
    }
    {
        auto g1 = Game("3pS/4P/5/5/5 b -");
        g1.apply(MT::make_move("1a2b+")).apply(MT::make_move("2a2b"));
        const auto h1 = g1.hash_with_history();
        auto g2 = Game("3pS/4P/5/5/5 b -");
        g2.apply(MT::make_move("1a2b")).apply(MT::make_move("2a2b"));
        const auto h2 = g2.hash_with_history();
        CHECK_EQUAL(h1, h2);
    }
    {
        auto g1 = Game("3gB/5/5/5/4K b -");
        auto g2 = Game("3gB/5/5/5/4K b -");
        CHECK_EQUAL(g1.get_zobrist_hash(), g2.get_zobrist_hash());
        g1.apply(MT::make_move("1a2b")).apply(MT::make_move("2a2b"));
        g2.apply(MT::make_move("1a3c"))
            .apply(MT::make_move("2a3a"))
            .apply(MT::make_move("3c2b"))
            .apply(MT::make_move("3a2b"));
        CHECK_EQUAL(g1.get_zobrist_hash(), g2.get_zobrist_hash());
        CHECK_TRUE(g1.hash_with_history() != g2.hash_with_history());
    }
}

TEST(test_minishogi_game, apply)
{
    {
        auto game = Game();
        game.apply(MT::make_move(SQ_4E, SQ_3D));
        STRCMP_EQUAL("rbsgk/4p/5/P1G2/K1SBR w - 2", NT::to_sfen(game).c_str());
    }
}

TEST(test_minishogi_game, undo)
{
    {
        // no promotion no capturing
        auto game = Game();
        game.apply(MT::make_move(SQ_4E, SQ_3D));
        CHECK_EQUAL(1, game.ply());
        game.undo();
        CHECK_EQUAL(0, game.ply());
        STRCMP_EQUAL("rbsgk/4p/5/P4/KGSBR b - 1", NT::to_sfen(game).c_str());
    }
    {
        // undo capturing move
        auto game = Game();
        game.apply(MT::make_move(SQ_1E, SQ_1B));
        CHECK_EQUAL(1, game.get_stand(vshogi::BLACK).count(FU));
        game.undo();
        CHECK_EQUAL(0, game.get_stand(vshogi::BLACK).count(FU));
        STRCMP_EQUAL("rbsgk/4p/5/P4/KGSBR b - 1", NT::to_sfen(game).c_str());
    }
    {
        // undo promotion
        auto game = Game("rbsgk/4p/5/P4/KGSRB b -");
        game.apply(MT::make_move(SQ_1E, SQ_5A, true));
        CHECK_EQUAL(
            static_cast<int>(B_UM), static_cast<int>(game.get_board()[SQ_5A]));
        game.undo();
        STRCMP_EQUAL("rbsgk/4p/5/P4/KGSRB b - 1", NT::to_sfen(game).c_str());
    }
    {
        auto game = Game("4k/4r/5/5/4K b P");
        game.apply(MT::make_move(FU, SQ_1C));
        game.undo();
        CHECK_TRUE(game.in_check());
        CHECK_EQUAL(SQ_1B, game.get_state().find_checker_square());
    }
    {
        // undo ignoring check & undo drop move
        auto game = Game("4k/4p/4K/5/5 b P");
        game.apply(MT::make_move(FU, SQ_5B));
        CHECK_EQUAL(0, game.get_stand(vshogi::BLACK).count(FU));
        CHECK_EQUAL(vshogi::WHITE_WIN, game.get_result());
        game.undo();
        CHECK_EQUAL(1, game.get_stand(vshogi::BLACK).count(FU));
        CHECK_EQUAL(vshogi::ONGOING, game.get_result());
        CHECK_TRUE(game.in_check());
    }
}

TEST(test_minishogi_game, is_legal)
{
    {
        // Turn: WHITE
        // White: FU
        //     5   4   3   2   1
        //   *---*---*---*---*---*
        // A |   |   |   |   |   |
        //   *---*---*---*---*---*
        // B |   |-OU|   |   |   |
        //   *---*---*---*---*---*
        // C |   |   |-HI|   |   |
        //   *---*---*---*---*---*
        // D |   |+OU|   |   |   |
        //   *---*---*---*---*---*
        // E |-KI|   |   |   |   |
        //   *---*---*---*---*---*
        // Black: -
        auto g = Game("5/1k3/2r2/1K3/g4 w p");
        CHECK_TRUE(g.is_legal(MT::make_move(FU, SQ_4C)));
    }
    {
        // Turn: BLACK
        // White: FU
        //     5   4   3   2   1
        //   *---*---*---*---*---*
        // A |-HI|-KA|-GI|-KI|   |
        //   *---*---*---*---*---*
        // B |   |   |   |-OU|-FU|
        //   *---*---*---*---*---*
        // C |   |   |   |   |   |
        //   *---*---*---*---*---*
        // D |+FU|+OU|   |   |   |
        //   *---*---*---*---*---*
        // E |   |+KI|+GI|+KA|+HI|
        //   *---*---*---*---*---*
        // Black: -
        auto g = Game("rbsg1/3kp/5/PK3/1GSBR b -");
        CHECK_FALSE(g.is_legal(MT::make_move(SQ_1A, SQ_2B)));
    }
    {
        // Turn: WHITE
        // White: FU
        //     5   4   3   2   1
        //   *---*---*---*---*---*
        // A |-HI|-KA|-GI|-KI|   |
        //   *---*---*---*---*---*
        // B |   |   |   |-OU|-FU|
        //   *---*---*---*---*---*
        // C |   |   |   |   |   |
        //   *---*---*---*---*---*
        // D |+FU|+OU|   |   |   |
        //   *---*---*---*---*---*
        // E |   |+KI|+GI|+KA|+HI|
        //   *---*---*---*---*---*
        // Black: -
        auto g = Game("rbsg1/3kp/5/PK3/1GSBR w -");
        CHECK_FALSE(g.is_legal(MT::make_move(SQ_1A, SQ_2B)));
    }
    {
        // Turn: BLACK
        // White: -
        //     5   4   3   2   1
        //   *---*---*---*---*---*
        // A |   |   |   |   |   |
        //   *---*---*---*---*---*
        // B |+OU|-KA|   |-RY|   |
        //   *---*---*---*---*---*
        // C |   |   |+KA|   |   |
        //   *---*---*---*---*---*
        // D |   |   |   |-KI|   |
        //   *---*---*---*---*---*
        // E |   |   |   |   |-OU|
        //   *---*---*---*---*---*
        // Black: -
        auto g = Game("5/Kb1+r1/2B2/3g1/4k b -");
        CHECK_FALSE(g.is_legal(MT::make_move(SQ_3C, SQ_1E)));
    }
}

TEST(test_minishogi_game, test_is_check)
{
    {
        // standard check
        auto g = Game("4k/4p/5/5/K3R b -");
        CHECK_TRUE(g.is_check(MT::make_move("1e1b")));
        CHECK_FALSE(g.is_check(MT::make_move("1e1c")));
    }
    {
        // discovered check
        auto g = Game("4k/5/5/4S/K3R b -");
        CHECK_TRUE(g.is_check(MT::make_move("1d2e")));
        CHECK_TRUE(g.is_check(MT::make_move("1d2c")));
        CHECK_FALSE(g.is_check(MT::make_move("1d1c")));
    }
}

TEST(test_minishogi_game, get_legal_moves)
{
    {
        auto g = Game();
        const auto& actual = g.get_legal_moves();
        CHECK_TRUE(
            std::find(
                actual.cbegin(), actual.cend(), MT::make_move(SQ_5D, SQ_5C))
            != actual.cend());
        CHECK_FALSE(
            std::find(
                actual.cbegin(),
                actual.cend(),
                MT::make_move(SQ_5D, SQ_5C, true))
            != actual.cend());
        CHECK_FALSE(
            std::find(
                actual.cbegin(), actual.cend(), MT::make_move(SQ_5D, SQ_5B))
            != actual.cend());
    }
    {
        // W: -KAx2
        // +---+---+---+---+---+
        // |   |-HI|+NG|   |-OU|
        // +---+---+---+---+---+
        // |   |+HI|   |   |   |
        // +---+---+---+---+---+
        // |   |+OU|   |   |   |
        // +---+---+---+---+---+
        // |   |   |   |   |   |
        // +---+---+---+---+---+
        // |   |   |   |   |   |
        // +---+---+---+---+---+
        // B: +FUx2 +KIx2 +GI
        auto g = Game("1r+S1k/1R3/1K3/5/5 b 2b2P2GS 1");
        const auto& actual = g.get_legal_moves();

        CHECK_TRUE(
            std::find(actual.cbegin(), actual.cend(), MT::make_move(FU, SQ_1C))
            != actual.cend());
        CHECK_FALSE(
            std::find(actual.cbegin(), actual.cend(), MT::make_move(FU, SQ_5A))
            != actual.cend()); // Unmovable
        CHECK_FALSE(
            std::find(actual.cbegin(), actual.cend(), MT::make_move(FU, SQ_1B))
            != actual.cend()); // drop pawn mate

        CHECK_TRUE(
            std::find(
                actual.cbegin(), actual.cend(), MT::make_move(SQ_4B, SQ_4A))
            != actual.cend());
        CHECK_TRUE(
            std::find(
                actual.cbegin(),
                actual.cend(),
                MT::make_move(SQ_4B, SQ_4A, true))
            != actual.cend());
        CHECK_FALSE(
            std::find(
                actual.cbegin(), actual.cend(), MT::make_move(SQ_4B, SQ_5A))
            != actual.cend());
        CHECK_FALSE(
            std::find(
                actual.cbegin(), actual.cend(), MT::make_move(SQ_4B, SQ_5B))
            != actual.cend()); // discovered check
    }
    {
        // Turn: BLACK
        // White: -
        //     5   4   3   2   1
        //   *---*---*---*---*---*
        // A |-HI|-KA|-GI|+KA|-OU|
        //   *---*---*---*---*---*
        // B |   |   |   |   |   |
        //   *---*---*---*---*---*
        // C |   |   |   |   |   |
        //   *---*---*---*---*---*
        // D |+FU|   |   |   |-FU|
        //   *---*---*---*---*---*
        // E |+OU|+KI|+GI|   |+HI|
        //   *---*---*---*---*---*
        // Black: KI
        auto g = Game("rbsBk/5/5/P3p/KGS1R b G 5");
        const auto& actual = g.get_legal_moves();
        CHECK_TRUE(
            std::find(
                actual.cbegin(),
                actual.cend(),
                MT::make_move(SQ_2A, SQ_1B, true))
            != actual.cend());
        CHECK_FALSE(
            std::find(
                actual.cbegin(),
                actual.cend(),
                MT::make_move(SQ_1E, SQ_1D, true))
            != actual.cend());
    }
    {
        // Turn: WHITE
        // White: -
        //     5   4   3   2   1
        //   *---*---*---*---*---*
        // A |+UM|   |-GI|   |   |
        //   *---*---*---*---*---*
        // B |+KA|   |-KI|   |-FU|
        //   *---*---*---*---*---*
        // C |   |   |   |-OU|   |
        //   *---*---*---*---*---*
        // D |+FU|+GI|   |+HI|   |
        //   *---*---*---*---*---*
        // E |+OU|+KI|   |   |+HI|
        //   *---*---*---*---*---*
        // Black: -
        auto g = Game("+B1s2/B1g1p/3k1/PS1R1/KG2R w - 10");
        const auto& actual = g.get_legal_moves();
        CHECK_FALSE(
            std::find(
                actual.cbegin(), actual.cend(), MT::make_move(SQ_3A, SQ_2D))
            != actual.cend());
    }
    {
        // Turn: BLACK
        // White: GI
        //     5   4   3   2   1
        //   *---*---*---*---*---*
        // A |+TO|   |   |-KI|-OU|
        //   *---*---*---*---*---*
        // B |   |+FU|-KA|-GI|   |
        //   *---*---*---*---*---*
        // C |   |   |-KA|   |   |
        //   *---*---*---*---*---*
        // D |   |+HI|   |   |   |
        //   *---*---*---*---*---*
        // E |+OU|+KI|   |   |-RY|
        //   *---*---*---*---*---*
        // Black: -
        auto g = Game("+P2gk/1Pbs1/2b2/1R3/KG2+r b s 2");
        const auto& actual = g.get_legal_moves();
        CHECK_FALSE(
            std::find(
                actual.cbegin(), actual.cend(), MT::make_move(SQ_4B, SQ_4A))
            != actual.cend());
        CHECK_TRUE(
            std::find(
                actual.cbegin(),
                actual.cend(),
                MT::make_move(SQ_4B, SQ_4A, true))
            != actual.cend());
    }
    {
        // Turn: BLACK
        // White: -
        //     5   4   3   2   1
        //   *---*---*---*---*---*
        // A |+HI|   |   |-KI|-OU|
        //   *---*---*---*---*---*
        // B |   |   |   |   |   |
        //   *---*---*---*---*---*
        // C |   |   |   |   |+KI|
        //   *---*---*---*---*---*
        // D |   |+FU|   |   |   |
        //   *---*---*---*---*---*
        // E |+OU|   |   |   |   |
        //   *---*---*---*---*---*
        // Black: FU
        auto g = Game("R2gk/5/4G/1P3/K4 b P");
        const auto& actual = g.get_legal_moves();
        CHECK_FALSE(
            std::find(actual.cbegin(), actual.cend(), MT::make_move(FU, SQ_1B))
            != actual.cend()); // drop pawn mate
        CHECK_FALSE(
            std::find(actual.cbegin(), actual.cend(), MT::make_move(FU, SQ_4B))
            != actual.cend()); // two pawns on the same file
        CHECK_FALSE(
            std::find(actual.cbegin(), actual.cend(), MT::make_move(FU, SQ_3A))
            != actual.cend()); // unmovable after drop
        CHECK_TRUE(
            std::find(actual.cbegin(), actual.cend(), MT::make_move(FU, SQ_3B))
            != actual.cend());
    }
    {
        // W:
        // +---+---+---+---+---+
        // |+KA|   |   |   |-OU|
        // +---+---+---+---+---+
        // |   |+KI|   |-FU|-HI|
        // +---+---+---+---+---+
        // |+GI|   |   |   |-GI|
        // +---+---+---+---+---+
        // |+HI|+FU|   |-KI|   |
        // +---+---+---+---+---+
        // |+OU|   |   |   |-KA|
        // +---+---+---+---+---+
        // B:
        auto g = Game("B3k/1G1pr/S3s/RP1g1/K3b b - 1");

        const auto& actual = g.get_legal_moves();
        CHECK_EQUAL(8, actual.size());
    }
    {
        // W: -FU
        // +---+---+---+---+---+
        // |+KA|   |   |   |-KA|
        // +---+---+---+---+---+
        // |+HI|+KI|   |-OU|   |
        // +---+---+---+---+---+
        // |+GI|+FU|   |   |-GI|
        // +---+---+---+---+---+
        // |   |   |   |   |-HI|
        // +---+---+---+---+---+
        // |+OU|   |-KI|   |   |
        // +---+---+---+---+---+
        // B:
        auto g = Game("B3b/RG1k1/SP2s/4r/K1g2 w p 1");

        const auto& actual = g.get_legal_moves();
        CHECK_EQUAL(
            // clang-format off
            4 // -OU (SQ_2A, SQ_1B, SQ_3C, SQ_2C)
            + 1 // -GI (SQ_2D)
            + 6 // -HI (SQ_5D, SQ_4D, SQ_3D, SQ_2D, SQ_1E, SQ_1E+)
            + 3 // -KI (SQ_3D, SQ_4E, SQ_2E)
            + 10, // -FU (41, 31, 21, 32, 12, 33, 23, 44, 34, 24)
            // clang-format on
            actual.size());
    }
    {
        // Turn: BLACK
        // White: -
        //     5   4   3   2   1
        //   *---*---*---*---*---*
        // A |   |   |   |   |-OU|
        //   *---*---*---*---*---*
        // B |+OU|   |   |   |   |
        //   *---*---*---*---*---*
        // C |   |+KA|   |   |   |
        //   *---*---*---*---*---*
        // D |   |   |   |   |   |
        //   *---*---*---*---*---*
        // E |   |   |   |   |   |
        //   *---*---*---*---*---*
        // Black: -
        auto g = Game("4k/K4/1B3/5/5 b - 1");

        const auto& actual = g.get_legal_moves();
        CHECK_EQUAL(
            // clang-format off
            6 // +KA (SQ_2A, SQ_2A+, SQ_3B, SQ_5D, SQ_3D, SQ_2E)
            + 4, // +OU (SQ_5A, 4A, 4B, 5C)
            // clang-format on
            actual.size());
    }
    {
        // Turn: WHITE
        // White: -
        //     5   4   3   2   1
        //   *---*---*---*---*---*
        // A |+UM|   |-GI|   |   |
        //   *---*---*---*---*---*
        // B |+KA|   |-KI|   |-FU|
        //   *---*---*---*---*---*
        // C |   |   |   |-OU|   |
        //   *---*---*---*---*---*
        // D |+FU|+GI|   |+HI|   |
        //   *---*---*---*---*---*
        // E |+OU|+KI|   |   |+HI|
        //   *---*---*---*---*---*
        // Black: -
        auto g = Game("+B1s2/B1g1p/3k1/PS1R1/KG2R w - 10");
        const auto& actual = g.get_legal_moves();
        CHECK_EQUAL(0, actual.size());
    }
    {
        // Turn: BLACK
        // White: -
        //     5   4   3   2   1
        //   *---*---*---*---*---*
        // A |+GI|   |   |   |   |
        //   *---*---*---*---*---*
        // B |   |   |   |   |   |
        //   *---*---*---*---*---*
        // C |   |   |   |   |   |
        //   *---*---*---*---*---*
        // D |   |   |   |   |   |
        //   *---*---*---*---*---*
        // E |+OU|   |   |   |-OU|
        //   *---*---*---*---*---*
        // Black: -
        auto g = Game("S4/5/5/5/K3k b -");
        const auto& actual = g.get_legal_moves();
        CHECK_EQUAL(2 + 3, actual.size());
    }
}

TEST(test_minishogi_game, result)
{
    {
        auto game = Game();
        game.apply(MT::make_move(SQ_2E, SQ_4C));
        CHECK_EQUAL(vshogi::ONGOING, game.get_result());
        game.apply(MT::make_move(SQ_1B, SQ_1C));
        CHECK_EQUAL(vshogi::ONGOING, game.get_result());
        game.apply(MT::make_move(SQ_1E, SQ_2E));
        CHECK_EQUAL(vshogi::ONGOING, game.get_result());
        game.apply(MT::make_move(SQ_1C, SQ_1D));
        CHECK_EQUAL(vshogi::ONGOING, game.get_result());
        game.apply(MT::make_move(SQ_2E, SQ_2A, true));
        CHECK_EQUAL(vshogi::BLACK_WIN, game.get_result());
    }
    {
        auto game = Game();
        game.apply(MT::make_move(SQ_1E, SQ_1D))
            .apply(MT::make_move(SQ_5A, SQ_5B))
            .apply(MT::make_move(SQ_1D, SQ_1E))
            .apply(MT::make_move(SQ_5B, SQ_5A));
        CHECK_EQUAL(vshogi::ONGOING, game.get_result()); // #repeat = 2
        game.apply(MT::make_move(SQ_1E, SQ_1D))
            .apply(MT::make_move(SQ_5A, SQ_5B))
            .apply(MT::make_move(SQ_1D, SQ_1E))
            .apply(MT::make_move(SQ_5B, SQ_5A));
        CHECK_EQUAL(vshogi::ONGOING, game.get_result()); // #repeat = 3
        game.apply(MT::make_move(SQ_1E, SQ_1D))
            .apply(MT::make_move(SQ_5A, SQ_5B))
            .apply(MT::make_move(SQ_1D, SQ_1E));
        CHECK_EQUAL(vshogi::ONGOING, game.get_result());
        game.apply(MT::make_move(SQ_5B, SQ_5A)); // #repeat = 4
        CHECK_EQUAL(4, game.count_repetitions());
        CHECK_EQUAL(vshogi::WHITE_WIN, game.get_result());
    }
    {
        auto game = Game();
        game.apply(MT::make_move(SQ_5D, SQ_5C))
            .apply(MT::make_move(SQ_2A, SQ_3B));
        game.apply(MT::make_move(SQ_1E, SQ_1B)); // #repeat = 1
        game.apply(MT::make_move(SQ_1A, SQ_2A))
            .apply(MT::make_move(SQ_1B, SQ_2B))
            .apply(MT::make_move(SQ_2A, SQ_1A))
            .apply(MT::make_move(SQ_2B, SQ_1B)); // #repeat = 2
        CHECK_EQUAL(vshogi::ONGOING, game.get_result());
        game.apply(MT::make_move(SQ_1A, SQ_2A))
            .apply(MT::make_move(SQ_1B, SQ_2B))
            .apply(MT::make_move(SQ_2A, SQ_1A))
            .apply(MT::make_move(SQ_2B, SQ_1B)); // #repeat = 3
        CHECK_EQUAL(vshogi::ONGOING, game.get_result());
        game.apply(MT::make_move(SQ_1A, SQ_2A))
            .apply(MT::make_move(SQ_1B, SQ_2B))
            .apply(MT::make_move(SQ_2A, SQ_1A));
        CHECK_EQUAL(vshogi::ONGOING, game.get_result());
        game.apply(MT::make_move(SQ_2B, SQ_1B)); // #repeat = 4
        CHECK_EQUAL(vshogi::WHITE_WIN, game.get_result());
    }
    {
        auto game = Game("4k/5/5/5/4R b -");
        CHECK_EQUAL(vshogi::BLACK_WIN, game.get_result());
    }
}

TEST(test_minishogi_game, to_jpn)
{
    {
        auto game = Game("5/2G2/G4/5/5 b -");
        {
            const auto m = MT::make_move("5c4b");
            const auto actual = NT::to_jpn(m, game);
            STRCMP_EQUAL(u8"\uFF14\u4E8C\u91D1\u4E0A", actual.c_str());
        }
    }
    {
        auto game = Game("+B3+B/5/5/5/5 b -");
        {
            const auto m = MT::make_move("1a3c");
            const auto actual = NT::to_jpn(m, game);
            STRCMP_EQUAL(u8"\uff13\u4e09\u99ac\u53f3", actual.c_str());
        }
        {
            const auto m = MT::make_move("5a3c");
            const auto actual = NT::to_jpn(m, game);
            STRCMP_EQUAL(u8"\uff13\u4e09\u99ac\u5de6", actual.c_str());
        }
    }
}

} // namespace test_vshogi::test_minishogi
