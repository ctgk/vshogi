# Devlog

## Implementation

```diff
diff --git a/python/vshogi/dlshogi/_network/_network.py b/python/vshogi/dlshogi/_network/_network.py
index f509bc0b..9f17376f 100644
--- a/python/vshogi/dlshogi/_network/_network.py
+++ b/python/vshogi/dlshogi/_network/_network.py
@@ -30,6 +30,7 @@ class PolicyValueNetwork(th.nn.Module):
         bottleneck_channels: int,
         num_backbone_blocks: int,
         *,
+        attention_groups: int = 8,
         feature_promotion_zone: bool = False,
         action_value_head: bool = False,
     ):
@@ -58,8 +59,8 @@ class PolicyValueNetwork(th.nn.Module):
             (
                 np.eye(shape[0] * shape[1]).reshape(1, *shape, *shape),
                 game_class.get_local_attentions(),
-                game_class.get_adjacent_attention()[None, ...],
-                game_class.get_diagonal_attention()[None, ...],
+                game_class.get_adjacent_attentions()[:4],
+                game_class.get_diagonal_attentions()[:4],
             ),
             axis=0,
         )
```

## Results

```
$ for s in leshogi minishogi judkins_shogi; for i in (seq -f "%04g" 2 2 10); python -m vshogi match $s -p1 (ls {$s}_attentions8/{$s}_*/models/model_{$i}.tflite) -p2 (ls {$s}_develop/{$s}_*/models/model_{$i}.tflite) --num-games-each 2 --az-search-second 0.005; end; end
```

`p1` is `*_attentions8`; `p2` is `*_develop`. Each row represents 1,600 games. Statistical significance is a two-sided exact binomial test comparing wins against losses, excluding draws (`H0: P(win)=P(loss)=50%`). P-values are unadjusted; Bonferroni correction across all 15 comparisons uses $α=0.05/15=0.00333$.

### Leshogi

| Model | Wins | Draws | Losses | Win rate | Exact p-value | Significant at 5% |
|---|---:|---:|---:|---:|---:|:---:|
| 0002 | 835 | 2 | 763 | 52.19% | 0.0757 | No |
| 0004 | 750 | 1 | 849 | 46.88% | 0.0142 | Yes |
| 0006 | 689 | 11 | 900 | 43.06% | $1.32 \times 10^{-7}$ | Yes, Bonferroni |
| 0008 | 758 | 4 | 838 | 47.38% | 0.0480 | Yes |
| 0010 | 776 | 5 | 819 | 48.50% | 0.293 | No |

### Minishogi

| Model | Wins | Draws | Losses | Win rate | Exact p-value | Significant at 5% |
|---|---:|---:|---:|---:|---:|:---:|
| 0002 | 734 | 0 | 866 | 45.88% | 0.00105 | Yes, Bonferroni |
| 0004 | 811 | 0 | 789 | 50.69% | 0.600 | No |
| 0006 | 832 | 0 | 768 | 52.00% | 0.115 | No |
| 0008 | 749 | 0 | 851 | 46.81% | 0.0115 | Yes |
| 0010 | 758 | 0 | 842 | 47.38% | 0.0380 | Yes |

### Judkins Shogi

| Model | Wins | Draws | Losses | Win rate | Exact p-value | Significant at 5% |
|---|---:|---:|---:|---:|---:|:---:|
| 0002 | 758 | 1 | 841 | 47.38% | 0.0403 | Yes |
| 0004 | 823 | 5 | 772 | 51.44% | 0.211 | No |
| 0006 | 755 | 4 | 841 | 47.19% | 0.0333 | Yes |
| 0008 | 729 | 2 | 869 | 45.56% | 0.000503 | Yes, Bonferroni |
| 0010 | 768 | 2 | 830 | 48.00% | 0.127 | No |
