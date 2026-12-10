# Devlog

## $\lambda-return$

## What is $\lambda-return?$

A $\lambda$-return is a training target that combines all available $n$-step value estimates between one-step bootstrapping and the final game position.

For a position $i$, let $q_{i+k}$ be the position value $k$ plies ahead and let $γ$ be the discount factor. Because shogi positions alternate between the two players, the sign alternates by ply:

$$
G_i^{\lambda}
=
\frac{
\sum_{k=0}^{T-i}
\lambda^k\,γ^k (-1)^k q_{i+k}
}{
\sum_{k=0}^{T-i}\lambda^k
}
,
$$

where $T$ is the terminal position. The factor $\lambda^k$ gives a geometrically decreasing contribution to estimates farther in the future.

- $\lambda=0$: use only $q_i$, the shortest/bootstrap target.
- $0<\lambda<1$: blend nearby and increasingly distant position values.
- $\lambda=1$: give equal $\lambda$-return weight to all positions along the game record.

Thus, $\lambda$ trades bootstrap bias against return variance. A small $\lambda$ updates from a nearby learned value with low variance; a large $\lambda$ uses more of the recorded game outcome but can increase variance.

## Weighted $\lambda$-return

A weighted $\lambda$-return additionally accounts for off-policy importance when the recorded game path differs from the policy used to train the network.

Let $ρ_t$ be the position importance weight at ply $t$. The weighted target is

$$
G_i^{\lambda,ρ}
=
\frac{
\sum_{k=0}^{T-i}
w_{i,k}\,γ^k (-1)^k q_{i+k}
}{
\sum_{k=0}^{T-i} w_{i,k}
},
\qquad
w_{i,k}=\lambda^k\frac{ρ_i}{ρ_{i+k}}.
$$

The importance ratio $ρ_i/ρ_{i+k}$ reduces the contribution of future positions as they become less representative of the policy distribution at position $i$. For this reason, an importance-weighted $\lambda$-return retains longer-horizon information while limiting variance from strongly off-policy trajectories.

## Implementation

```diff
$ git diff HEAD^ python/vshogi/dlshogi/_read_kifu.py
diff --git a/python/vshogi/dlshogi/_read_kifu.py b/python/vshogi/dlshogi/_read_kifu.py
index 534f4f97..44dfd31b 100644
--- a/python/vshogi/dlshogi/_read_kifu.py
+++ b/python/vshogi/dlshogi/_read_kifu.py
@@ -80,6 +80,7 @@ def read_kifu(
         follow_any_path=follow_any_path,
     )
     df['value01'] = df['value'].apply(lambda v: np.clip((v + 1) / 2, 0.0, 1.0))
+    df["weight"] = df["weight"].apply(lambda w: max(w, 0.01))
     return df


@@ -129,7 +130,9 @@ def _compute_lambda_returns(
                     * (2 * ((len(q_values) - i) % 2) - 1)
                 )
         else:
-            weights = np.power(lambda_, np.arange(n))
+            importance = np.maximum(df["weight"].values.ravel()[i:], 1e-5)
+            importance = importance[0] / importance
+            weights = np.power(lambda_, np.arange(n)) * importance
             if not follow_any_path:
                 weights *= np.cumprod([True] + is_best[i:-1])
             lambda_returns.append(
@@ -183,7 +186,7 @@ def _compute_weight(
             axis=1,
         ).values
         weights = np.cumprod(weights[::-1])[::-1]
-        return np.maximum(weights, 0.01)
+        return weights
     dq = (df['q_value'].values[:-2] - df['q_value'].values[2:]).tolist() + [
         0.0,
         0.0,
```

## Results

```
$ for s in leshogi minishogi judkins_shogi; for i in (seq -f "%04g" 2 2 10); python -m vshogi match $s -p1 (ls {$s}_weighted_lambda_return/{$s}_*/models/model_{$i}.tflite) -p2 (ls {$s}_develop/{$s}_*/models/model_{$i}.tflite) --num-games-each 2 --az-search-second 0.005 --show-outer-pbar; end; end
```

### Leshogi

In this matchup, the weighted $\lambda$-return models are player 1 and the previous models are player 2. Win score is $(W+0.5D)/1600$, and net wins are $W-L$. Significance is assessed with a two-sided binomial test against the null hypothesis of equal win rates, excluding draws and using $p<0.05$.

| Model checkpoint | Weighted $\lambda$-return wins | Draws | Previous-model wins | Win score | Net wins | Statistically significant |
|---:|---:|---:|---:|---:|---:|---|
| 0002 | 819 | 4 | 777 | 51.31% | +42 | No |
| 0004 | 747 | 6 | 847 | 46.88% | -100 | Yes |
| 0006 | 675 | 0 | 925 | 42.19% | -250 | Yes |
| 0008 | 755 | 4 | 841 | 47.31% | -86 | Yes |
| 0010 | 811 | 4 | 785 | 50.81% | +26 | No |
| **Total** | **3,807** | **18** | **4,175** | **47.70%** | **-368** | **Yes** |

The weighted $\lambda$-return has positive net wins at checkpoints 0002 and 0010, but neither margin is statistically significant. It performs significantly worse at checkpoints 0004, 0006, and 0008, with the largest deficit at checkpoint 0006. Across all 8,000 games, the previous model scores 52.30% and has a statistically significant net win advantage of 368 games.

### Minishogi

In this matchup, the weighted $\lambda$-return models are player 1 and the previous models are player 2. Win score is $(W+0.5D)/1600$, and net wins are $W-L$. Significance is assessed with a two-sided binomial test against the null hypothesis of equal win rates, excluding draws and using $p<0.05$.

| Model checkpoint | Weighted $\lambda$-return wins | Draws | Previous-model wins | Win score | Net wins | Statistically significant |
|---:|---:|---:|---:|---:|---:|---|
| 0002 | 804 | 0 | 796 | 50.25% | +8 | No |
| 0004 | 871 | 0 | 729 | 54.44% | +142 | Yes |
| 0006 | 828 | 0 | 772 | 51.75% | +56 | No |
| 0008 | 784 | 0 | 816 | 49.00% | -32 | No |
| 0010 | 881 | 0 | 719 | 55.06% | +162 | Yes |
| **Total** | **4,168** | **0** | **3,832** | **52.10%** | **+336** | **Yes** |

The weighted $\lambda$-return performs best at checkpoints 0004 and 0010 and shows no statistically significant advantage at checkpoints 0002 or 0006. At checkpoint 0008, it loses by 32 games, but that margin is not significant. Across all 8,000 games, the weighted variant scores 52.10% and has a statistically significant net win advantage of 336 games.

### Judkins Shogi

In this matchup, the weighted $\lambda$-return models are player 1 and the previous models are player 2. Win score is $(W+0.5D)/1600$, and net wins are $W-L$. Significance is assessed with a two-sided binomial test against the null hypothesis of equal win rates, excluding draws and using $p<0.05$.

| Model checkpoint | Weighted $\lambda$-return wins | Draws | Previous-model wins | Win score | Net wins | Statistically significant |
|---:|---:|---:|---:|---:|---:|---|
| 0002 | 855 | 5 | 740 | 53.47% | +115 | Yes |
| 0004 | 836 | 0 | 764 | 52.25% | +72 | Yes |
| 0006 | 856 | 2 | 742 | 53.50% | +114 | Yes |
| 0008 | 839 | 6 | 755 | 52.63% | +84 | Yes |
| 0010 | 794 | 3 | 803 | 49.72% | -9 | No |
| **Total** | **4,180** | **16** | **3,804** | **52.35%** | **+376** | **Yes** |

The weighted $\lambda$-return leads from checkpoints 0002 through 0008, with a consistent margin of roughly 72-115 net wins. Checkpoint 0010 reverses the result slightly, with the previous model ahead by nine wins. Across all 8,000 games, the weighted variant scores 52.35% and has a net win advantage of 376 games.

## Discussion

The strongest interpretation is that weighted $\lambda$-returns are sensitive to policy concentration and the tactical structure of each game variant.

Leshogi is the densest variant: it has the smallest board relative to its initial piece count, the lowest policy entropy, and the highest average probability assigned to the maximum move. It also has lance moves and a 30.3% drop frequency. These properties make Leshogi positions highly interactive and often strongly tactical. The policy-based importance weight can rapidly shrink on trajectories that diverge from the evolving policy, reducing the effective contribution of distant Q-value estimates. In this experiment, the fixed $\lambda=0.6$ weighting may therefore discard useful tactical horizons and produce noisier or less representative targets. This is consistent with Leshogi's overall loss of 368 games.

Minishogi and Judkins Shogi have higher policy entropy and lower maximum-move probabilities, so their policy distributions leave more room for alternatives. In these variants, policy-based weighting appears to provide a useful correction for off-policy trajectories without removing too much longer-horizon information. This interpretation is consistent with their positive overall margins: +336 wins in Minishogi and +376 wins in Judkins Shogi.

Game length is unlikely to be the main explanation. The average lengths are similar—24.40 plies in Leshogi, 25.06 in Minishogi, and 25.00 in Judkins Shogi—while the weighted-return outcomes differ substantially. The more plausible difference is the interaction between policy concentration, tactical density, drops, and importance weighting.

This remains a hypothesis because the experiment changed the return target together with a policy-based weighting rule and did not isolate $\lambda$, importance decay, or backup path. A Leshogi-only sweep of unweighted versus weighted returns and of $\lambda$ values would test whether the issue is excessive policy weighting or an unsuitable $\lambda$ for Leshogi.

## Conclusion

Based on the obtained evidence, the policy-weighted $\lambda$-return should not be adopted for standard 9x9 Shogi at this time.

The conclusion is based on three observations:

- **Policy concentration provides a plausible boundary condition.** Leshogi, the most policy-concentrated tested variant, showed a statistically significant overall loss of 368 net wins with weighted $\lambda$-returns.
- **Less concentrated variants improved.** Judkins Shogi and Minishogi showed statistically significant overall gains of 376 and 336 net wins, respectively.
- **Standard Shogi is more uncertain than the positive cases.** Although standard 9x9 Shogi is assumed to have lower policy concentration than the tested variants, this has not been measured and no standard-Shogi experiment is available. The extrapolation is therefore weaker than direct cross-variant evidence.

The mixed experiment also does not isolate the mechanism: $\lambda$, importance decay, and backup path were not varied independently. Consequently, the positive results in Minishogi and Judkins Shogi do not establish that policy weighting itself is beneficial. The Leshogi loss shows that applying it globally carries a material risk.

Given the cost of a dedicated standard-Shogi comparison, the prudent decision is to **retain the current unweighted configuration for standard 9x9 Shogi**. The weighted strategy remains a promising research hypothesis, but the available evidence is insufficient to justify changing a production or default training configuration for standard Shogi.
