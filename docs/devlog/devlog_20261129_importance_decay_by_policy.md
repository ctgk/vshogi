# Devlog: Importance decay by policy

## Training

```
$ for i in (seq -w 0 19); for d in 1.0 -1.0; python -m vshogi mcgs cycler minishogi --cycles 10 --output minishogi_decay_{$d}_{$i} --play-jobs 10 --play-num-games 1000 --play-simulations 100 --train-loss-importance-decay $d --train-validation-threshold 0.01 --train-device mps; end; end
```

## Result

```
$ for i in (seq -f "%04g" 2 2 10); python -m vshogi match minishogi -p1 (ls minishog
i_decay_-1.0_*/models/model_{$i}.tflite) -p2 (ls minishogi_decay_1.0_*/models/model_
{$i}.tflite) --num-games-each 2 --az-search-second 0.005 --show-outer-pbar; end
```

| Model checkpoint | Policy based decay wins | Draws | No decay wins | Win score* | Net wins |
|---:|---:|---:|---:|---:|---:|
| 0002 | 924 | 74 | 602 | 60.1% | +322 |
| 0004 | 960 | 148 | 492 | 66.8% | +468 |
| 0006 | 1,091 | 33 | 476 | 69.2% | +615 |
| 0008 | 1,080 | 24 | 496 | 68.3% | +584 |
| 0010 | 991 | 47 | 562 | 63.4% | +429 |

\*Win score $=(W+0.5D)/1600$. Policy based decay consistently outperformed no decay, with the largest margin at checkpoint `0006`.
