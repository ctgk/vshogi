import contextlib
import os
import typing as tp
import warnings
from glob import glob

import click as cl
import joblib
import numpy as np
from joblib.parallel import Parallel, delayed
from tqdm import tqdm

import vshogi as vs


class _SelfPlayWorker:
    def __init__(self, **kwargs) -> None:
        self._shogi_variant: tp.Literal[
            "minishogi", "judkins_shogi", "shogi"
        ] = kwargs["shogi"]
        self._num_games: int = kwargs["num_games"]
        self._coeff_puct: float = kwargs["coeff_puct"]
        self._epsilon_greedy: float = kwargs["epsilon_greedy"]
        self.kldgain_threshold: float = kwargs["kldgain_threshold"]
        self._dfpn_search_root: int = kwargs["dfpn_root"]
        self._dfpn_search_leaf: int = kwargs["dfpn_leaf"]
        self.simulations: int = kwargs["simulations"]
        self._simulations_original: int = kwargs["simulations"]
        self._temperature: float = kwargs["temperature"]
        self._n_jobs: int = kwargs["jobs"]
        self._job_size: int = kwargs["job_size"]
        self._timeout: int = kwargs["job_timeout"]
        self._dump_unselected_threshold: float = kwargs[
            "dump_unselected_threshold"
        ]

    def __call__(
        self,
        tflite_path: str | None,
        tflite_path_others: tp.List[str],
        kifu_dir: str,
        max_random_moves: int,
    ) -> None:
        name = (
            "none"
            if tflite_path is None
            else tflite_path.split("/")[-1].split(".")[0]
        )
        print(
            f'Self-play ({name}) with others: '
            + ', '.join(
                p.split('/')[-1].split('.')[0] for p in tflite_path_others
            ),
        )
        if not os.path.isdir(kifu_dir):
            os.makedirs(kifu_dir)
        index_start = len(glob(os.path.join(kifu_dir, 'kifu_*.tsv*')))
        if self._n_jobs <= 1:
            self._run_self_play_single(
                tflite_path=tflite_path,
                tflite_path_others=tflite_path_others,
                kifu_dir=kifu_dir,
                kifu_index_range=range(
                    index_start, index_start + self._num_games
                ),
                max_random_moves=max_random_moves,
            )
        else:
            self._run_self_play_parallel(
                tflite_path=tflite_path,
                tflite_path_others=tflite_path_others,
                kifu_dir=kifu_dir,
                kifu_index_groups=[
                    range(i, i + self._job_size)
                    for i in range(
                        index_start,
                        index_start + self._num_games,
                        self._job_size,
                    )
                ],
                max_random_moves=max_random_moves,
                n_jobs=self._n_jobs,
            )

    def validate(
        self, latest: str, num_games: int = 10
    ) -> tuple[float, list[str]]:
        previous = self._get_previous_models(latest, max_models=10)
        if (self._n_jobs == 1) or (len(previous) <= 1):
            scores = [
                self._validate(latest, prev, num_games).score()
                for prev in previous
            ]
        else:
            with _tqdm_joblib(
                tqdm(
                    total=len(previous),
                    desc="Play against previous models",
                    ncols=80,
                ),
            ):
                records: list[vs.Record] = Parallel(
                    n_jobs=min(self._n_jobs, len(previous)),
                    timeout=self._timeout,
                )(
                    delayed(self._validate)(
                        latest,
                        prev,
                        num_games,
                        show_pbar=False,
                    )
                    for prev in previous
                )
            for prev, record in zip(previous, records):
                msg = (
                    f"{latest.split('/')[-1].split('.')[0]} vs "
                    f"{prev.split('/')[-1].split('.')[0]} = {record.wdl()}"
                )
                print(msg)
            scores = [r.score() for r in records]
        indices = np.argsort(scores)[:9]  # low -> high
        average_score = np.mean([s / num_games for s in scores])
        models = [previous[i] for i in indices if scores[i] < num_games * 0.5]
        return average_score, models

    @staticmethod
    def _get_previous_models(latest: str, max_models: int) -> list[str]:
        index = int(latest.split("_")[-1].split(".")[0])
        path_template = "_".join(latest.split("_")[:-1] + ["{:04d}.tflite"])
        if index == 0:
            return []
        p = np.arange(1, index + 1).astype(float) ** 2
        p /= p.sum()
        previous = sorted(
            [
                path_template.format(i)
                for i in np.random.choice(
                    index, size=min(10, index), replace=False, p=p
                )
            ],
            reverse=True,
        )
        return previous

    def _validate(
        self,
        latest: str,
        previous: str,
        num_games: int = 10,
        *,
        show_pbar: bool = True,
    ) -> vs.Record:
        game_class = getattr(getattr(vs, self._shogi_variant), 'Game')
        player_latest = self._load_player(latest)
        player_prev = self._load_player(previous)
        record = vs.Record()
        iterator = range(num_games)
        if show_pbar:
            iterator = tqdm(iterator, ncols=100)
        for n in iterator:
            if n % 2 == 0:
                result = vs.play_game(
                    game_class(),
                    player_latest,
                    player_prev,
                    draw_on_max_moves=True,
                ).result
                record += vs.Record.from_black_result(result)
            else:
                result = vs.play_game(
                    game_class(),
                    player_prev,
                    player_latest,
                    draw_on_max_moves=True,
                ).result
                record += vs.Record.from_white_result(result)
            if show_pbar:
                iterator.set_description(
                    f'{player_latest.name} vs {player_prev.name} '
                    f'= {record.wdl()}'
                )
        return record

    def _run_self_play_single(
        self,
        tflite_path: str | None,
        tflite_path_others: list[str],
        kifu_dir: str,
        kifu_index_range: tp.Iterable[int],
        max_random_moves: int,
        show_pbar: bool = True,
    ):
        player = self._load_player(tflite_path)
        player_others = [
            player for _ in range(10 - len(tflite_path_others))
        ] + [self._load_player(path) for path in tflite_path_others]
        iterator = kifu_index_range
        if show_pbar:
            iterator = tqdm(
                iterator,
                ncols=100,
                desc=f"{player.name} vs {player.name}",
            )
        for i in iterator:
            suffix = ''
            player_black = player
            player_white = player
            if (i // 10) % 2 == 0:
                player_white = player_others[i % len(player_others)]
                if player_white is not player:
                    suffix = f'_W{player_white.name}'
            else:
                player_black = player_others[i % len(player_others)]
                if player_black is not player:
                    suffix = f'_B{player_black.name}'
            self._play_game_and_dump_log(
                player_black,
                player_white,
                file_path=kifu_dir + '/' + f'kifu_{i:05d}{suffix}.tsv',
                main=None if player_black is player_white else player,
                max_random_moves=max_random_moves,
            )

    def _run_self_play_parallel(
        self,
        tflite_path: str | None,
        tflite_path_others: list[str],
        kifu_dir: str,
        kifu_index_groups: tp.Iterable[tp.Iterable[int]],
        max_random_moves: int,
        n_jobs: int,
    ):
        name = (
            'none'
            if tflite_path is None
            else tflite_path.split('/')[-1].split('.')[0]
        )
        with _tqdm_joblib(
            tqdm(
                total=len(kifu_index_groups),
                ncols=100,
                desc=f'{name} vs {name}',
            ),
        ):
            try:
                Parallel(n_jobs=n_jobs, timeout=self._timeout)(
                    delayed(self._run_self_play_single)(
                        tflite_path,
                        tflite_path_others,
                        kifu_dir,
                        indices,
                        max_random_moves,
                        show_pbar=False,
                    )
                    for indices in kifu_index_groups
                )
            except Exception as e:
                print(f"Self-play task timed out: {e}")

    def _load_player(self, tflite_path: str | None) -> vs.engine.AlphaZero:
        return vs.engine.AlphaZero(
            (
                (
                    lambda g: (
                        np.zeros(g.num_dlshogi_policy, dtype=np.float32),
                        vs.engine.piece_value_func(g),
                    )
                )
                if tflite_path is None
                else vs.dlshogi.PolicyValueFunction(tflite_path)
            ),
            coeff_puct=self._coeff_puct,
            epsilon_greedy=self._epsilon_greedy,
            kldgain_threshold=self.kldgain_threshold,
            dfpn_search_root=self._dfpn_search_root,
            dfpn_search_leaf=self._dfpn_search_leaf,
            name=(
                'none'
                if tflite_path is None
                else tflite_path.split('/')[-1].split('.')[0]
            ),
        )

    def _play_game_and_dump_log(
        self,
        black: vs.engine.AlphaZero,
        white: vs.engine.AlphaZero,
        file_path: str,
        main: vs.engine.AlphaZero | None,
        max_random_moves: int,
    ) -> None:
        game = self._play_game(black, white, main, max_random_moves)
        with open(file_path, "w") as f:
            self._dump_game_log(f, game)
        if 0.0 <= self._dump_unselected_threshold < 1.0:
            with open(file_path.replace("kifu", "unselected"), "w") as f:
                self._dump_unselected_log(f, game)

    def _play_game(
        self,
        black: vs.engine.Engine,
        white: vs.engine.Engine,
        main: vs.engine.Engine | None,
        max_random_moves: int = 320,
    ) -> vs.Game:
        max_moves = 320
        game_class = getattr(getattr(vs, self._shogi_variant), "Game")
        game: vs.Game = game_class()
        game.q_value_log = []
        game.policy_log = []
        game.unselected_log = []
        num_random_moves = (
            np.random.choice(max_random_moves + 1)
            if np.isfinite(max_random_moves)
            else max_random_moves
        )
        for _ in range(max_moves):
            if game.result != vs.Result.ONGOING:
                break
            player = black if game.turn == vs.Color.BLACK else white
            self._search(player, main, game)
            if self._found_mate(player, game):
                break
            self._log_policy_value(main or player, game)
            move = self._select(player, game, num_random_moves)
            self._log_unselected(main or player, game, move)
            game.apply(move)
            black.apply(move)
            if white is not black:
                white.apply(move)
        else:
            game.declare_draw()
        black.clear()
        white.clear()
        return game

    def _search(self, player, main, game):
        self._set_game_and_search(
            player,
            game,
            sims=(
                self.simulations
                if (main is None) or (player is main)
                else self._simulations_original
            ),
        )
        if (main is not None) and (main is not player):
            self._set_game_and_search(main, game, self.simulations)

    @staticmethod
    def _set_game_and_search(
        player: vs.engine.Engine, game: vs.Game, sims: int
    ):
        if not player.is_ready():
            player.set_game(game)
        player.search(sims - player.get_search_count())

    def _found_mate(self, player: vs.engine.Engine, game: vs.Game) -> bool:
        if (
            player.proved_mate()
            and player.get_q_value() > 0
            and ((mate_moves := player.get_mate_moves()) is not None)
        ):
            for i, m in enumerate(mate_moves):
                game.apply(m)
                game.q_value_log.append(1.0 if i % 2 == 0 else -1.0)
                game.policy_log.append({})
            if game.result != vs.Result.ONGOING:
                return True
            else:
                for _ in mate_moves:
                    game.undo()
        return False

    def _select(
        self,
        player: vs.engine.Engine,
        game: vs.Game,
        num_random_moves: int,
    ) -> vs.Move:
        if game.ply() < num_random_moves:
            move = player.select(temperature=self._temperature)
        else:
            move = player.select()
        if hash(move) == 0:
            raise ValueError(
                f"Invalid move ({move}) selected at the game, "
                f"{game.to_sfen()}.\n{player._tree(depth=2)}"
            )
        return move

    def _log_policy_value(
        self,
        player: vs.engine.AlphaZero,
        game: vs.Game,
    ) -> None:
        policy = player.get_improved_policy()
        policy = {m.to_sfen(): v for m, v in policy.items()}
        game.policy_log.append(policy)
        game.q_value_log.append(player.get_q_value())

    def _log_unselected(
        self,
        player: vs.engine.AlphaZero,
        game: vs.Game,
        selected_move: vs.Move,
    ) -> None:
        if not hasattr(player, "get_visit_counts"):
            return
        visit_counts = player.get_visit_counts()
        values = player.get_q_values()
        log = {}
        for move in values.keys():
            if move == selected_move:
                continue
            if (move not in values) or (move not in visit_counts):
                msg = (
                    f"Move {move.to_sfen()} not found in the child nodes "
                    f"of {type(player)} at {game.to_sfen()}"
                )
                warnings.warn(msg, UserWarning)
                continue  # something wrong
            max_visits = max(visit_counts.values())
            if visit_counts[move] < max(
                max_visits * self._dump_unselected_threshold, 10
            ):
                continue
            value = values[move]
            p_max = max(game.policy_log[-1].values())
            p = game.policy_log[-1][move.to_sfen()]
            log[move.to_sfen()] = {
                "sfen": type(game)(game.to_sfen())
                .apply(move)
                .to_sfen(include_move_count=False),
                "value": -value,
                "weight": 0.01 * p / p_max,
            }
        game.unselected_log.append(log)

    @staticmethod
    def _dump_game_log(file_: tp.TextIO, game: vs.Game) -> None:
        r = str(game.result)
        if "ONGOING" in r:
            raise ValueError("The game is still ongoing")
        game.dump_log(
            (
                lambda g, i: g.get_sfen_at(i, include_move_count=False),
                lambda g, i: g.get_move_at(i).to_sfen(),
                lambda _, i: (
                    0
                    if 'DRAW' in r
                    else (2 * (('BLACK' in r) is (i % 2 == 0)) - 1)
                ),
                lambda g, i: g.q_value_log[i],
                lambda g, i: g.policy_log[i],
            ),
            names=('sfen', 'move', 'result', 'q_value', 'policy'),
            file_=file_,
        )

    @staticmethod
    def _dump_unselected_log(file_: tp.TextIO, game: vs.Game) -> None:
        r = str(game.result)
        if "ONGOING" in r:
            raise ValueError("The game is still ongoing")
        game.dump_log(
            (
                lambda g, i: g.get_sfen_at(i, include_move_count=False),
                lambda g, i: (
                    {} if i >= len(g.unselected_log) else g.unselected_log[i]
                ),
            ),
            names=("sfen", "action_values"),
            file_=file_,
        )

    @classmethod
    def wrap_options(cls, prefix: str = "") -> tp.Callable:
        if prefix and (not prefix.endswith("-")):
            prefix = prefix + "-"
        wrappers = list(cls._get_cli_options(prefix).values())

        def decorator(func: tp.Callable) -> tp.Callable:
            for wrap in reversed(wrappers):
                func = wrap(func)
            return func

        return decorator

    @staticmethod
    def _get_cli_options(prefix: str = "") -> dict[str, tp.Callable]:
        return {
            "num-games": cl.option(
                f"--{prefix}num-games",
                default=100,
                show_default=True,
                help="Number of self-play games to generate per iteration.",
            ),
            "dfpn-root": cl.option(
                f"--{prefix}dfpn-root",
                default=10000,
                show_default=True,
                help="DFPN search limit for root nodes",
            ),
            "dfpn-leaf": cl.option(
                f"--{prefix}dfpn-leaf",
                default=100,
                show_default=True,
                help="DFPN search limit for leaf nodes",
            ),
            "simulations": cl.option(
                f"--{prefix}simulations",
                default=100,
                show_default=True,
                help=(
                    "Number of search simulations per move; "
                    "higher is stronger but slower."
                ),
            ),
            "coeff-puct": cl.option(
                f"--{prefix}coeff-puct",
                default=4.0,
                show_default=True,
                help=(
                    "PUCT exploration constant; larger values increase "
                    "search exploration."
                ),
            ),
            "epsilon-greedy": cl.option(
                f"--{prefix}epsilon-greedy",
                default=0.1,
                show_default=True,
                help="",
            ),
            "kldgain-threshold": cl.option(
                f"--{prefix}kldgain-threshold",
                default=1e-4,
                show_default=True,
                help=(
                    "Early-stop threshold based on KL-divergence gain during "
                    "search; smaller values search longer."
                ),
            ),
            "temperature": cl.option(
                f"--{prefix}temperature",
                default=1.0,
                show_default=True,
                help=(
                    "Sampling temperature for move selection during random "
                    "opening moves; lower is greedier."
                ),
            ),
            "random-rate": cl.option(
                f"--{prefix}random-rate",
                default=0.5,
                show_default=True,
                help=(
                    "Fraction of recent average game length used to set "
                    "random opening moves."
                ),
            ),
            "dump-unselected-threshold": cl.option(
                f"--{prefix}dump-unselected-threshold",
                default=1.0,
                show_default=True,
                help=(
                    "Relative visit threshold for dumping unselected moves: "
                    "dump moves with at least max(10, max visits * threshold) "
                    "visits; set outside [0, 1) to disable dumping."
                ),
            ),
            "validation-threshold": cl.option(
                f"--{prefix}validation-threshold",
                default=0.55,
                show_default=True,
                help=(
                    "Minimum average score against previous models required "
                    "to accept a newly trained model."
                ),
            ),
            "jobs": cl.option(
                f"--{prefix}jobs",
                default=1,
                show_default=True,
                help=(
                    "Number of parallel workers for self-play; "
                    "1 runs sequentially."
                ),
            ),
            "job-size": cl.option(
                f"--{prefix}job-size",
                default=1,
                show_default=True,
                help="Number of games per parallel job.",
            ),
            "job-timeout": cl.option(
                f"--{prefix}job-timeout",
                default=10 * 60,
                show_default=True,
                help="Timeout of a job in seconds.",
            ),
        }


@contextlib.contextmanager
def _tqdm_joblib(tqdm_object):
    class TqdmBatchCompletionCallback(joblib.parallel.BatchCompletionCallBack):
        def __call__(self, *args, **kwargs):
            tqdm_object.update(n=self.batch_size)
            return super().__call__(*args, **kwargs)

    old_batch_callback = joblib.parallel.BatchCompletionCallBack
    joblib.parallel.BatchCompletionCallBack = TqdmBatchCompletionCallback
    try:
        yield tqdm_object
    finally:
        joblib.parallel.BatchCompletionCallBack = old_batch_callback
        tqdm_object.close()
