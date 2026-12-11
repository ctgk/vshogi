# Devlog: Piece Mask Feature

## Theory

Piece masks had high feature importance in the following literature:
https://journals.sagepub.com/doi/pdf/10.3233/FAIA240763

## Implementation

```diff
diff --git a/cpp/include/vshogi/common/state.hpp b/cpp/include/vshogi/common/state.hpp
index 19d36dab..e1925659 100644
--- a/cpp/include/vshogi/common/state.hpp
+++ b/cpp/include/vshogi/common/state.hpp
@@ -217,8 +217,7 @@ public:
         const Piece& captured,
         const DirectionEnum& checker_dir_0,
         const DirectionEnum& checker_dir_1);
-    void
-    to_feature_map(float* const data, const bool promotion_zone = false) const;
+    void to_feature_map(float* const data, const bool piece_mask = false) const;
     std::uint64_t zobrist_hash(const bool& hash_stands = true) const
     {
         auto out = m_board.zobrist_hash();
@@ -397,22 +396,26 @@ State<P>& State<P>::undo_discard(
 }

 template <class P>
-void State<P>::to_feature_map(
-    float* const data, const bool promotion_zone) const
+void State<P>::to_feature_map(float* const data, const bool piece_mask) const
 {
     // data[c][r][f]
     constexpr uint sp_types = num_stand_piece_types;
     constexpr uint ch_half = sp_types + num_piece_types;
     to_feature_map(data, m_turn);
     to_feature_map(data + ch_half * C::num_squares, ~m_turn);
-    if (promotion_zone) {
+    if (piece_mask) {
         float* const ptr = data + ch_half * 2u * C::num_squares;
         std::fill_n(ptr, C::num_squares, 0.f);
-        for (auto sq : C::square_iterator()) {
-            if (ST::in_promotion_zone(sq, BLACK))
-                ptr[sq] = 1.f;
-            else if (ST::in_promotion_zone(sq, WHITE))
-                ptr[sq] = -1.f;
+        for (uint i = C::num_squares; i--;) {
+            const auto sq = static_cast<Square>(
+                (m_turn == BLACK) ? i : (C::num_squares - 1 - i));
+            if (m_board.is_empty(sq))
+                continue;
+            const auto& p = m_board[sq];
+            if (PT::get_color(p) == m_turn)
+                ptr[i] = 1.f;
+            else
+                ptr[i] = -1.f;
         }
     }
 }
```

## Results

```
$ for s in leshogi; for i in (seq -f "%04g" 10 10); python -m vshogi match $s -p1 (ls {$s}_true_*/model
s/model_{$i}.tflite) -p2 (ls {$s}_false_*/models/model_{$i}.tflite) --num-games-each 2 --az-search-seco
nd 0.005 --show-outer-pbar; end; end
W1211 22:18:50.911000 95103 /Users/ctgk/.pyenv/versions/3.12.12/envs/vshogi-3.12.12/lib/python3.12/site-packages/torch/distributed/elastic/multiprocessing/redirects.py:29] NOTE: Redirects are currently not supported in Windows or MacOs.
  0%|                                                                          | 0/400 [00:00<?, ?it/s]INFO: Created TensorFlow Lite XNNPACK delegate for CPU.
p1 vs p2 = 129W-1D-1470L: 100%|██████████████████████████████████████| 400/400 [03:54<00:00,  1.71it/s]
player1: ('leshogi_true_00/models/model_0010.tflite', 'leshogi_true_01/models/model_0010.tflite', 'leshogi_true_02/models/model_0010.tflite', 'leshogi_true_03/models/model_0010.tflite', 'leshogi_true_04/models/model_0010.tflite', 'leshogi_true_05/models/model_0010.tflite', 'leshogi_true_06/models/model_0010.tflite', 'leshogi_true_07/models/model_0010.tflite', 'leshogi_true_08/models/model_0010.tflite', 'leshogi_true_09/models/model_0010.tflite', 'leshogi_true_10/models/model_0010.tflite', 'leshogi_true_11/models/model_0010.tflite', 'leshogi_true_12/models/model_0010.tflite', 'leshogi_true_13/models/model_0010.tflite', 'leshogi_true_14/models/model_0010.tflite', 'leshogi_true_15/models/model_0010.tflite', 'leshogi_true_16/models/model_0010.tflite', 'leshogi_true_17/models/model_0010.tflite', 'leshogi_true_18/models/model_0010.tflite', 'leshogi_true_19/models/model_0010.tflite')
player2: ('leshogi_false_00/models/model_0010.tflite', 'leshogi_false_01/models/model_0010.tflite', 'leshogi_false_02/models/model_0010.tflite', 'leshogi_false_03/models/model_0010.tflite', 'leshogi_false_04/models/model_0010.tflite', 'leshogi_false_05/models/model_0010.tflite', 'leshogi_false_06/models/model_0010.tflite', 'leshogi_false_07/models/model_0010.tflite', 'leshogi_false_08/models/model_0010.tflite', 'leshogi_false_09/models/model_0010.tflite', 'leshogi_false_10/models/model_0010.tflite', 'leshogi_false_11/models/model_0010.tflite', 'leshogi_false_12/models/model_0010.tflite', 'leshogi_false_13/models/model_0010.tflite', 'leshogi_false_14/models/model_0010.tflite', 'leshogi_false_15/models/model_0010.tflite', 'leshogi_false_16/models/model_0010.tflite', 'leshogi_false_17/models/model_0010.tflite', 'leshogi_false_18/models/model_0010.tflite', 'leshogi_false_19/models/model_0010.tflite')
p1 vs p2 = 129W-1D-1470L
```
