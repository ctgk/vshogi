# Devlog

## Training

```
$ for s in minishogi; for i in (seq -w 0 19); for p in policy policy^0.5; for ma in 1.0 10.0; for mi in 0.01 1e-6; for r in sum max; python -m vshogi mcgs cycler {$s} --cycles 5 --output {$s}_importance/{$s}_{$p}_ma{$ma}_mi{$mi}_r{$r}_{$i} --play-jobs 5 --play-num-games 100 --play-simulations 100 --play-validation-threshold 0.0 --train-loss-importance-decay $p --train-loss-maximum-importance $ma --train-loss-minimum-importance $mi --train-loss-importance-reduction $r --train-device mps; end; end; end; end; end; end
```

## Results

The match totals are shown below.  Each row contains 1,600 games; win, draw, and loss rates are percentages of that total.  Points are scored as 1 for a win and 0.5 for a draw.  `p1` uses `policy^0.5`, while `p2` uses `policy`.

### Leshogi

| Cycle | Win | Draw | Loss | Win % | Draw % | Loss % | Score % |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 810 | 2 | 788 | 50.625% | 0.125% | 49.250% | 50.6875% |
| 4 | 750 | 5 | 845 | 46.875% | 0.3125% | 52.8125% | 47.0313% |
| 6 | 813 | 0 | 787 | 50.8125% | 0.000% | 49.1875% | 50.8125% |
| 8 | 809 | 0 | 791 | 50.5625% | 0.000% | 49.4375% | 50.5625% |
| 10 | 795 | 3 | 802 | 49.6875% | 0.1875% | 50.1250% | 49.7813% |
| **All** | **3977** | **10** | **4013** | **49.7125%** | **0.1250%** | **50.1625%** | **49.7750%** |

Leshogi shows a small positive result.  It performs best at cycle 6 (50.81% score) and weakest at cycle 4 (47.03% score).  Across all cycles, the overall result is nearly even, with `policy^0.5` trailing by 0.225 percentage points in score.

### Minishogi

| Cycle | Win | Draw | Loss | Win % | Draw % | Loss % | Score % |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 705 | 0 | 895 | 44.0625% | 0.000% | 55.9375% | 44.0625% |
| 4 | 851 | 0 | 749 | 53.1875% | 0.000% | 46.8125% | 53.1875% |
| 6 | 734 | 0 | 866 | 45.8750% | 0.000% | 54.1250% | 45.8750% |
| 8 | 853 | 0 | 747 | 53.3125% | 0.000% | 46.6875% | 53.3125% |
| 10 | 883 | 0 | 717 | 55.1875% | 0.000% | 44.8125% | 55.1875% |
| **All** | **4026** | **0** | **3974** | **50.3250%** | **0.000%** | **49.6750%** | **50.3250%** |

Minishogi has no draws.  The result is initially negative at cycle 2, recovers strongly from cycle 4 onward, and peaks at cycle 10 with 55.1875% score.  Overall, `policy^0.5` wins by 0.65 percentage points.

### Judkins Shogi

| Cycle | Win | Draw | Loss | Win % | Draw % | Loss % | Score % |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 813 | 4 | 783 | 50.8125% | 0.2500% | 48.9375% | 50.9375% |
| 4 | 821 | 6 | 773 | 51.3125% | 0.3750% | 48.3125% | 51.5000% |
| 6 | 858 | 5 | 737 | 53.6250% | 0.3125% | 46.0625% | 53.7813% |
| 8 | 805 | 3 | 792 | 50.3125% | 0.1875% | 49.5000% | 50.4063% |
| 10 | 841 | 6 | 753 | 52.5625% | 0.3750% | 47.0625% | 52.7500% |
| **All** | **4138** | **24** | **3838** | **51.7250%** | **0.3000%** | **47.9750%** | **51.8750%** |

Judkins Shogi gives the clearest positive result.  It has a positive score at every cycle, peaks at cycle 6 (53.7813%), and totals 51.875% score across all cycles.
