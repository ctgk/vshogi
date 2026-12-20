# Devlog

ref: https://arxiv.org/pdf/2412.11979
ref: https://arxiv.org/pdf/2402.04494

Uniform data sampler performed better than that based on actual distribution.

## Results

```
$ for s in leshogi minishogi judkins_shogi; for i in (seq -f "%04g" 2 2 10); python -m vshogi match $s -p1 (ls {$s}_uniform_weight/{$s}_uniform_*/models/model_{$i}.tflite) -p2 (ls {$s}_uniform_weight/{$s}_sum_*/models/model_{$i}.tflite) --num-games-each 2 --az-search-second 0.005; end; end
```

### Leshogi

| Model cycle | Uniform wins | Draws | Sum-weight wins | Win rate (Uniform) |
|---:|---:|---:|---:|---:|
| 2 | 742 | 1 | 857 | 46.4% |
| 4 | 879 | 5 | 716 | 54.9% |
| 6 | 853 | 6 | 741 | 53.3% |
| 8 | 863 | 3 | 734 | 53.9% |
| 10 | 837 | 3 | 760 | 52.3% |
| **Total** | **4174** | **18** | **3808** | **52.2%** |

### Minishogi

| Model cycle | Uniform wins | Draws | Sum-weight wins | Win rate (Uniform) |
|---:|---:|---:|---:|---:|
| 2 | 788 | 0 | 812 | 49.2% |
| 4 | 922 | 0 | 678 | 57.6% |
| 6 | 876 | 0 | 724 | 54.8% |
| 8 | 844 | 0 | 756 | 52.8% |
| 10 | 860 | 0 | 740 | 53.8% |
| **Total** | **4290** | **0** | **3710** | **53.6%** |

### Judkins Shogi

| Model cycle | Uniform wins | Draws | Sum-weight wins | Win rate (Uniform) |
|---:|---:|---:|---:|---:|
| 2 | 858 | 5 | 737 | 53.6% |
| 4 | 824 | 8 | 768 | 51.5% |
| 6 | 897 | 1 | 702 | 56.1% |
| 8 | 822 | 8 | 770 | 51.4% |
| 10 | 828 | 2 | 770 | 51.7% |
| **Total** | **4229** | **24** | **3747** | **52.9%** |

Win rate is calculated as uniform wins divided by the 1,600 games in each model-cycle comparison. Each total row represents 8,000 games.
