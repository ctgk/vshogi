# Devlog: Initial player with random noise

## Implementation

```diff
$ git diff HEAD^
diff --git a/python/vshogi/dlshogi/_alpha_zero/_self_play_worker.py b/python/vshogi/dlshogi/_alpha_zero/_self_play_worker.py
index f677a2d4..2936d923 100644
--- a/python/vshogi/dlshogi/_alpha_zero/_self_play_worker.py
+++ b/python/vshogi/dlshogi/_alpha_zero/_self_play_worker.py
@@ -258,8 +258,18 @@ class _SelfPlayWorker:
             (
                 (
                     lambda g: (
-                        np.zeros(g.num_dlshogi_policy, dtype=np.float32),
-                        vs.engine.piece_value_func(g),
+                        (
+                            np.zeros(g.num_dlshogi_policy, dtype=np.float32)
+                            + np.random.uniform(
+                                -0.01, 0.01, size=g.num_dlshogi_policy
+                            ).astype(np.float32)
+                        ),
+                        np.clip(
+                            vs.engine.piece_value_func(g)
+                            + np.random.uniform(-0.01, 0.01),
+                            -1,
+                            1,
+                        ),
                     )
                 )
                 if tflite_path is None
```

## Results

```
$ for s in minishogi; for i in (seq -f "%04g" 1 5); python -m vshogi match $s -p1 (ls {$s}_random_noise/{$s}_*/models/model_{$i}.tflite) -p2 (ls {$s}_develop/{$s}_*/models/model_{$i}.tflite) --num-games-each 2 --az-search-second 0.005 --show-outer-pbar; end; end
```

## Minishogi

| Model | Wins | Draws | Losses | Win rate |
|---|---:|---:|---:|---:|
| 0001 | 739 | 0 | 861 | 46.19% |
| 0002 | 768 | 0 | 832 | 48.00% |
| 0003 | 721 | 0 | 879 | 45.06% |
| 0004 | 757 | 0 | 843 | 47.31% |
| 0005 | 815 | 0 | 785 | 50.94% |
| **Total** | **3,800** | **0** | **4,200** | **47.50%** |

The random-noise player lost overall to the develop player, winning 47.50% of games. Performance improved from model 0003 onward, with model 0005 reaching the highest win rate.
